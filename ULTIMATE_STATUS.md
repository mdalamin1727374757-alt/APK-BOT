# চূড়ান্ত অবস্থা (২০২৬-১২-২৬)

## আছে ও স্বয়ংক্রিয় টেস্টে পাস (Telegram ও AI নকল)
Build queue ও recovery, web-app signed APK, Website/Voice/Screenshot থেকে অ্যাপের flow, Owner Settings (৮ বিভাগ),
free token ও Stars plan, crash report, API ব্যবহার, dependency scan, syntax scan ও AI fix, git export,
Godot bus/truck/car/bike/open world (mission, career level, ৩টি bus model, gear/clutch/indicator, weather, save), LAN multiplayer

## লেখা হয়েছে, চালিয়ে দেখা হয়নি
GitHub Actions-এ AAB ও signed release APK; ClamAV দিয়ে upload scan (server-এ clamscan থাকলে তবেই কাজ করে,
Dockerfile ও Render-এ এটি নেই); Unity C# script (BusController, BuildScript); Docker/Render deploy; ফোনে APK

## হয়নি, কারণ
- বাস্তবসম্মত 3D bus, interior, বিস্তৃত map: তৈরি 3D asset লাগবে। গেম এখনো box model
- সম্পূর্ণ Unity integration ও পরীক্ষা: Unity Editor ও license লাগবে
- Godot থেকে AAB: Android Gradle build লাগে, এই পরিবেশে Google Maven বন্ধ
- বাইরের payment gateway: বটের ভেতরে digital পণ্য বিক্রিতে Telegram শুধু Stars অনুমোদন করে
- Git থেকে project import, DB connection pooling, নতুন ধরনের preview (আগের /preview HTML আছে), Level of Detail
