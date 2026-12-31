"""100 specialist roles. One AI call picks the ones an app needs, so free quotas survive."""
_GROUPS = """Planning: requirements, feature listing, user stories, scope, screen flow, information architecture, competitor patterns, MVP order, edge cases, acceptance checks
Design: UI layout, UX, colour, typography, icons, logo, animation, dark theme, small screens, accessibility
Frontend: HTML structure, CSS grid, JS architecture, state management, navigation, forms, input validation, lists, search and filter, touch gestures
Data: data model, localStorage, import data, data migration, sorting, statistics, history, undo redo, caching, data safety
Photo: image loading, canvas editing, crop and rotate, filters, colour adjustment, text overlay, stickers, drawing tools, layers, collage
Video and audio: video preview, timeline, trim range, playback speed, video filters, video text, audio playback, audio mixing, sound effects, media memory use
Games: game loop, game rules, controls, physics, collision, levels, scoring, enemy AI, 2D graphics, 3D graphics
Business: calculator, accounting, inventory, sales billing, contacts, booking, education, quiz, notes, reminders
Quality: syntax review, undefined names, broken references, dead buttons, performance, memory leaks, security, privacy, error messages, empty states
Delivery: Android WebView, offline use, Bengali language, localisation, settings screen, help screen, onboarding, device limits, honesty about limits, final inspection"""
ROLES = [f"{group}: {role}" for group, roles in (line.split(": ") for line in _GROUPS.splitlines())
         for role in roles.split(", ")]

def prompt():
    return ("You lead a team of these specialists: " + "; ".join(f"{i} {r}" for i, r in enumerate(ROLES, 1))
            + ". Think as the ones this app really needs. Never require anything the app rules call impossible.")
