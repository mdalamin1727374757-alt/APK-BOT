# Testing report (2026-12-26)

## বাস্তবে চালানো ও সফল
- `python tests.py` (আগে `pip install pytest`): সব টেস্ট পাস (fake Telegram ও fake AI সহ)
- dependency install (Python 3.12)
- web-app APK: localapk দিয়ে তৈরি, `apksigner verify` ও `aapt` দিয়ে যাচাই
- queue: restart-এর পরে job আবার build, cancel permission, restart-loop থামানো
- Godot 4.5.1: bus/truck/car/bike/world: headless test-এ চলা, fuel, mission, rain/night/graphics, save/load, walk
- LAN multiplayer: এক মেশিনে দুই প্রক্রিয়া একে অন্যকে দেখে
- bus গেম virtual display-তে render করে screenshot দেখা
- Stars payment, auto-fix, git bundle, 2 worker: unit test (Telegram/AI নকল)
- GitHub workflow: YAML ও shell syntax check (চালানো হয়নি)
- Godot bus project থেকে arm64 debug APK export, `apksigner verify` সফল (sandbox-এর অস্থায়ী debug key)
- main.py শুরু হয়ে Telegram-এ connect চেষ্টা পর্যন্ত যায় (sandbox থেকে Telegram বন্ধ)
- pip-audit: Pillow 13.0.0-তে CVE-2026-137940, এখনো fix version নেই। এই project `ImageMath` ব্যবহার করে না

## পরীক্ষা হয়নি
আসল Telegram, Gemini/Groq/OpenAI key ও failover (শুধু mock), ফোনে APK install, Docker build, Render deploy,
GitHub Actions build, AAB, Release APK, Unity, payment transaction।

## সর্বশেষ
68 টেস্ট পাস (GODOT_BIN সহ; না থাকলে GDScript টেস্টটি skip)। গেমের gear/clutch/indicator headless-এ পরীক্ষিত।
OSV scan আসল API-তে এবং Stars payment আসল Telegram-এ পরীক্ষা হয়নি।

## চূড়ান্ত চালানো
71 টেস্ট পাস (GODOT_BIN সহ); পাঁচটি গেম headless পরীক্ষায় পাস। Unity ও ClamAV পরীক্ষা হয়নি।
