import asyncio
from ai import ask

ROLES = [
    "Project Manager", "App Architect", "UI/UX Designer", "Android Developer",
    "Game Developer", "2D Game Designer", "3D Game Designer", "Bus Simulator Specialist",
    "Vehicle Physics Specialist", "Map & Environment Designer", "Animation Specialist",
    "Sound Designer", "Database Specialist", "Backend Developer", "Performance Optimizer",
    "Security Specialist", "Testing & QA", "Code Review", "AI Auto-Fix", "APK/AAB Release Manager"
]
# stages run in order; groups inside a stage run in parallel
STAGES = [[(1, 2)], [(3, 4), (8, 9, 10)], [(5, 6, 7, 11, 12)], [(13, 14, 15, 16)], [(17, 18, 19, 20)]]
CALLS = sum(len(s) for s in STAGES)

async def run(request, budget, progress, on_usage):
    results, context = [], ""
    for i, stage in enumerate(STAGES, 1):
        await progress(f"Team Leader: ধাপ {i}/{len(STAGES)} চলছে")
        async def one(group):
            names = ", ".join(f"{n:02d} {ROLES[n-1]} Expert" for n in group)
            system = (f"You are these experts in an app builder team: {names}. Understand Bangla, English and "
                      "Banglish. Reply in the user's language, concisely. You cannot run or build code, "
                      "so never claim anything was tested or built.")
            text, used = await ask(system, f"Request: {request}\nEarlier work:\n{context[-3000:]}",
                                   max(budget // CALLS, 1000))
            on_usage(used)
            return f"## {names}\n{text}\n"
        out = await asyncio.gather(*(one(g) for g in stage))
        results += out
        context += "".join(out)
    return "\n".join(results)
