# বট চালু করার ধাপ

## ১. তিনটি জিনিস জোগাড় করুন
- BOT_TOKEN: Telegram-এ @BotFather > /newbot
- OWNER_ID: Telegram-এ @userinfobot থেকে আপনার সংখ্যার ID
- AI key (অন্তত একটি): GEMINI_API_KEY, GROQ_API_KEY বা OPENAI_API_KEY

## ২. GitHub
1. এই ZIP extract করুন।
2. github.com > New repository > **Private**।
3. "uploading an existing file" চেপে extract করা সব ফাইল দিন > Commit।
   ZIP ফাইলটা নিজে আপলোড করবেন না।
4. .env নামে কোনো ফাইল বা কোনো key GitHub-এ দেবেন না।

## ৩. Render (GitHub শুধু কোড রাখে, বট চালায় না)
1. render.com > New > Blueprint > আপনার repository বাছুন।
2. BOT_TOKEN, OWNER_ID ও AI key বসান। যে key নেই সেটি ফাঁকা রাখুন।
3. Deploy। এটি paid (worker ও disk)।

## ৪. পরীক্ষা
Telegram-এ নিজের বটে /start দিন।

## নতুন ঐচ্ছিক সেটিং
- `DATABASE_URL`: Postgres-এর ঠিকানা দিলে প্রতি ১০ মিনিটে data-র encrypted কপি সেখানে থাকবে, সার্ভার রিসেট হলে ফিরে আসবে। `MASTER_KEY` বদলাবেন না।
- `WITH_BROWSER=1` ও `BROWSER_TEST=1`: APK-র আগে আসল ব্রাউজারে টেস্ট। ছোট ফ্রি সার্ভারে RAM কম পড়তে পারে।
- bKash/Nagad: `/freetokens` চালু করুন, `/rate 100` দিন (১ টাকা = ১০০ token), টাকা পাওয়ার SMS বটে forward করুন। User `/trx ID` পাঠালে নিজে মিলে যাবে।
