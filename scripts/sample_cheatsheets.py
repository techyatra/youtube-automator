"""Hand-written sample specs for the grid and spotlight formats, used by the
smoke test and the preview workflow (no Gemini needed)."""

GRID = {
    "format": "grid",
    "seconds": 12,
    "brand": "Tech Yatra",
    "title_top": "SQL + LINQ",
    "title_bottom": "IN MOTION",
    "subtitle": "Ek screen mein poora concept",
    "cta": "Save karo, interview se pehle kaam aayega",
    "tiles": [
        {"label": "WHERE", "caption": "sirf matching rows", "anim": "filter", "params": {}},
        {"label": "SELECT", "caption": "har row badlo", "anim": "map", "params": {}},
        {"label": "ORDER BY", "caption": "chhote se bada", "anim": "sort", "params": {}},
        {"label": "GROUP BY", "caption": "same wale saath", "anim": "group", "params": {}},
        {"label": "DISTINCT", "caption": "duplicate hatao", "anim": "distinct", "params": {}},
        {"label": "TOP 2", "caption": "pehle 2 rows", "anim": "take", "params": {"n": 2}},
        {"label": "OFFSET 2", "caption": "pehle 2 chhodo", "anim": "skip", "params": {"n": 2}},
        {"label": "COUNT", "caption": "kitni rows?", "anim": "count", "params": {"text": "5"}},
        {"label": "INNER JOIN", "caption": "dono mein common", "anim": "join", "params": {"variant": "inner"}},
        {"label": "LEFT JOIN", "caption": "A poora + match", "anim": "join", "params": {"variant": "left"}},
        {"label": "RIGHT JOIN", "caption": "B poora + match", "anim": "join", "params": {"variant": "right"}},
        {"label": "FULL JOIN", "caption": "A + B sab kuch", "anim": "join", "params": {"variant": "full"}},
    ],
}

GRID2 = {
    "format": "grid",
    "seconds": 12,
    "brand": "Tech Yatra",
    "title_top": "DEV BASICS",
    "title_bottom": "CHEAT SHEET",
    "subtitle": "Git, HTTP aur data structures",
    "cta": "Save karo, kal revise karna",
    "tiles": [
        {"label": "git push", "caption": "local se GitHub", "anim": "flow", "params": {"from": "Local", "to": "GitHub"}},
        {"label": "git pull", "caption": "GitHub se local", "anim": "flow", "params": {"from": "GitHub", "to": "Local"}},
        {"label": "branch", "caption": "naya raasta", "anim": "git", "params": {"variant": "branch"}},
        {"label": "merge", "caption": "wapas main mein", "anim": "git", "params": {"variant": "merge"}},
        {"label": "Stack.Push", "caption": "upar se daalo", "anim": "stack", "params": {"variant": "push"}},
        {"label": "Stack.Pop", "caption": "upar se nikalo", "anim": "stack", "params": {"variant": "pop"}},
        {"label": "Enqueue", "caption": "line mein peeche", "anim": "queue", "params": {"variant": "enqueue"}},
        {"label": "Dequeue", "caption": "aage wala bahar", "anim": "queue", "params": {"variant": "dequeue"}},
        {"label": "HTTP call", "caption": "request, response", "anim": "flow", "params": {"from": "Client", "to": "API", "variant": "round_trip"}},
        {"label": "404", "caption": "resource nahi mila", "anim": "badge", "params": {"text": "404", "color": "#ef4444"}},
        {"label": "retry", "caption": "fail ho to dobara", "anim": "loop", "params": {"text": "x3"}},
        {"label": "3-tier", "caption": "UI, API, DB", "anim": "layers", "params": {"items": ["UI", "API", "DB"]}},
    ],
}

SPOTLIGHT = {
    "format": "spotlight",
    "seconds_per_row": 3,
    "brand": "Tech Yatra",
    "title_top": "SQL QUERY",
    "title_bottom": "ASLI ORDER",
    "subtitle": "Likhte SELECT se ho, chalta FROM se hai",
    "cta": "Save karo, interview mein poochte hain",
    "rows": [
        {"label": "1. FROM / JOIN", "meaning": "Pehle tables aur joins banti hain", "code": "FROM Orders o JOIN Users u", "anim": "join", "params": {"variant": "inner"}},
        {"label": "2. WHERE", "meaning": "Phir rows filter hoti hain", "code": "WHERE o.Total > 500", "anim": "filter", "params": {}},
        {"label": "3. GROUP BY", "meaning": "Bachi rows groups mein", "code": "GROUP BY u.City", "anim": "group", "params": {}},
        {"label": "4. SELECT", "meaning": "Ab columns chune jaate hain", "code": "SELECT u.City, COUNT(*)", "anim": "map", "params": {}},
        {"label": "5. ORDER BY", "meaning": "Sabse last mein sorting", "code": "ORDER BY 2 DESC", "anim": "sort", "params": {}},
    ],
}

DOTNET11 = {
    "format": "spotlight",
    "seconds_per_row": 3,
    "brand": "Tech Yatra",
    "title_top": ".NET 11",
    "title_bottom": "NAYA KYA HAI",
    "subtitle": "November 2026 release, 5 kaam ki cheezein",
    "cta": "Save karo, upgrade se pehle kaam aayega",
    "rows": [
        {"label": "1. Union types", "meaning": "C# 15: ek value, kai possible types", "code": "// Success ya Error, dono mein se ek",
         "anim": "badge", "params": {"text": "A | B", "color": "#a855f7"}},
        {"label": "2. Runtime Async", "meaning": "Runtime khud async chalata hai", "code": "await GetOrdersAsync();",
         "anim": "flow", "params": {"from": "Task", "to": "Runtime"}},
        {"label": "3. LINQ FullJoin", "meaning": "Dono lists ke sab items, match ya nahi", "code": "orders.FullJoin(users, ...)",
         "anim": "join", "params": {"variant": "full"}},
        {"label": "4. Decimal128", "meaning": "Paise ke hisaab ka naya decimal", "code": "Decimal128 price;",
         "anim": "badge", "params": {"text": "128", "color": "#22c55e"}},
        {"label": "5. File-based apps", "meaning": "Ek .cs file mein doosri files jodo", "code": "#:include helpers.cs",
         "anim": "layers", "params": {"items": ["app.cs", "helpers.cs"]}},
    ],
}
