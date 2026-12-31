# MAX EDITOR BOT – ULTIMATE EDITION

This is an incremental upgrade of `appbuilder-bot-FINAL-v8.zip`. The original v8 source modules and assets are retained; this is not a clean-room rewrite.

## 1. Configure the bot

Copy `.env.example` to `.env` and set:

- `BOT_TOKEN` — token from Telegram BotFather
- `OWNER_ID` — numeric Telegram user ID
- At least one of `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`

Only these three AI providers are supported. Each has its own key and model setting. Provider fallback/cooldown behavior is retained in the existing AI module. Never commit `.env` or share API keys.

Optional variables include `MASTER_KEY`, `DATA_DIR`, `BACKUP_DIR`, `GITHUB_TOKEN`, and `BUILD_REPO`. Keep `MASTER_KEY` stable: changing it can make previously encrypted secrets/backups unreadable. The bot token is the legacy fallback source if no explicit master key is set.

## 2. Local installation

1. Extract this ZIP.
2. Install Python 3.12+.
3. Copy `.env.example` to `.env` and fill in the required values.
4. Install dependencies: `pip install -r requirements.txt`.
5. Start: `python main.py`.

Alternatively run `python setup.py` for interactive environment setup. The setup asks separately for the three optional AI keys.

## 3. Render / Docker deployment

The supplied `render.yaml` defines a Docker Background Worker and persistent disk. Create a new Blueprint from a private Git repository containing the extracted project, then set the required environment variables in the Render dashboard. Render deployments that do not offer direct ZIP upload require Git-based deployment; upload the extracted files to a private GitHub repository and connect it.

Generic Docker deployment:

```sh
docker build -t max-editor-bot .
docker run -d --restart unless-stopped --env-file .env \
  -v max-editor-data:/app/data max-editor-bot
```

Set `DATA_DIR=/app/data` and `BACKUP_DIR=/app/data/backups` when using the persistent volume. The SQLite database, queue and backups must reside on persistent storage.

## 4. Existing APK builder

The v8 project includes an APK build path. Native Gradle source builds use GitHub Actions: create a private build repository, configure a fine-grained GitHub token with the repository/workflow permissions described in the existing Owner Panel help, then configure the repository with `/buildrepo username/repository`.

The current inherited workflow is primarily a debug APK pipeline. **It is not a complete AAB/release signing pipeline.** A debug APK is not a Play Store release. Release signing requires a user-provided keystore and explicit approval; no signing key is generated or published automatically.

## 5. Game engine integrations

`engine_studio.py` adds:

- Godot-first project scaffolding: creates a real Godot 4 project archive with a 3D scene and Android export preset.
- Godot headless Android export adapter, requiring Godot 4, Android export templates and SDK on the worker.
- Optional Unity CLI adapter, requiring a licensed Unity Editor installation and Android Build Support.

The generated Godot project is a starter scene with placeholder geometry, **not a finished bus/truck/open-world simulator**. Real vehicle models, cockpit, physics tuning, passengers, traffic, maps, missions, sounds, animations and save progression still need implementation and assets. Unreal integration is not included.

## 6. Durable build queue

`build_queue.py` provides SQLite-backed enqueue, claim, retry, lease recovery, completion and history primitives. It is not yet connected to every Telegram build handler and does not by itself run background workers or parallel builds.

## 7. Preserved v8 functionality

The original modules/assets are retained, including Telegram routing and panels, user/admin controls, project tools, ZIP handling, encrypted 90-day database backup, APK wrapper/build logic, game demo assets, and original tests. Back up existing persistent data before upgrading.

## 8. Implemented vs incomplete

Implemented in this upgrade: exactly three AI providers in configuration; separate key setup; existing fallback/cooldown logic retained; 20 named specialist roles; Godot project scaffold and optional CLI export; optional Unity CLI invocation; durable queue primitive; Dockerfile; Render persistent worker Blueprint; environment template and documentation.

Partial or incomplete: complete screenshot/voice/website ingestion; fully featured professional simulator content; all requested app/game previews; queue integration into all Telegram build routes; AAB/release signing; complete worker supervision/parallelism; full project migration framework; all requested analytics and security scans; full automated app/game regression/performance testing.

## 9. Testing limitations

Offline syntax checks and isolated queue/Godot-scaffold smoke tests are included in `ULTIMATE_STATUS.md`. The complete inherited test suite could not be collected in the build environment because `aiogram` was not installed; dependency installation was attempted but network/DNS access to the package index was unavailable. Telegram, live AI providers, Android SDK/Gradle, Godot/Unity exports, Render deployment and real-device installation were not tested. Do not interpret these as passing tests.

## Build Queue, Monitor ও Godot (নতুন)
- `/jobs` নিজের build history, `/canceljob ID` বাতিল। Owner Panel-এ Build Queue ও Monitor button।
- Queue থাকে `DATA_DIR/build_queue.sqlite3`-এ; restart-এর পরেও রাখতে DATA_DIR persistent disk-এ থাকতে হবে।
- `/godot bus|truck|car নাম` Godot project ZIP দেয়। APK করতে কম্পিউটারে লাগবে: Godot 4.5.1 + export templates,
  JDK 17, Android SDK (platform-tools, build-tools), Editor Settings-এ SDK path ও debug keystore।
  তারপর Project > Export > Android।
- অবস্থা ও পরীক্ষা: ULTIMATE_STATUS.md, TESTING.md

## আরও নতুন ফিচার
| কমান্ড | কাজ |
|---|---|
| `/freetokens 20000` (Owner) | প্রত্যেক user মোট কত free token পাবে; `off` = আগের দৈনিক সীমা |
| `/give ID 50000` (Owner) | কাউকে বেশি token দেওয়া |
| `/addplan month 100 30 500000` (Owner) | নাম, Stars, দিন, token (0 = অসীম) |
| `/delplan month` (Owner) | plan মুছে ফেলা |
| `/buy`, `/mytokens` | plan কেনা, বাকি token দেখা |
| `/vuln ID` | dependency-র পরিচিত vulnerability (OSV) |
| `/scan ID`, `/fix ID` | ভুল খোঁজা; AI fix (ভুল কমলেই নতুন version সেভ হয়) |
| `/gitexport ID` | সব version-সহ git bundle |
| `/godot bus\|truck\|car\|bike\|world নাম` | Godot 4.5 গেম project |

- `BUILD_WORKERS` (1-8): সমান্তরাল build।
- AAB ও signed release APK: শুধু GitHub builder-এ। আগে repo সেট করা থাকলে workflow আপডেট করতে `/buildrepo owner/name` আবার চালান।
  Owner `/keystore` দিলে তবেই signing key তৈরি হয়; দুটি GitHub secret না থাকলে release file দেওয়া হয় না।
  Play Store-এর জন্য key-টি হারাবেন না।
- Multiplayer: একই Wi-Fi-তে একজন HOST, অন্যজন host-এর IP লিখে JOIN (UDP 24555)।
- DB migration চালুর সময় নিজে চলে, আগে `pre-migration-*.db` কপি রাখে।

- Free token শেষ হলে AI কাজ বন্ধ হয়, Premium কিনতে হয়। বাকি যতটুকুই থাকুক একটি শেষ request চলে, তাই সামান্য বেশি খরচ হতে পারে।
- কেনা token plan-এর মেয়াদ শেষে বাতিল হয়; আগে কেনা token আগে খরচ হয়। Free token থেকে যায়।
- `GODOT_BIN=/path/to/godot` দিলে `/scan` GDScript ভুলও ধরে।

## Owner Settings
বটে Owner Settings খুললে সব সেটিংস ৮টি বিভাগে পাবেন: Token ও Premium; User, অনুমতি ও সীমা; AI; Build ও App; বট ও মেনু; নিরাপত্তা; Backup ও Data; Monitor ও রিপোর্ট।
গ্রুপের অনুমতি ও AI নির্দেশনা: Owner Settings > বট ও মেনু > গ্রুপ সেটিংস।

## আরও
`/unity` Unity starter script দেয়। Owner Settings > Monitor ও রিপোর্ট-এ Crash Report ও API ব্যবহার।
Upload scan চাইলে server-এ ClamAV (`clamscan`) ও তার virus database দিন।

## Quality ফাইল
`quality_standard.md` অনুযায়ী AI অ্যাপ ও গেম লেখে। Owner Settings > AI সেটিংস থেকে দেখা ও বদলানো যায়। এটি মান বাড়ানোর নির্দেশনা, ফলাফলের নিশ্চয়তা নয়।
