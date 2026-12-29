"""Hand-written sample specs for the grid and spotlight formats, one or more per
subject (programming, AI, DevOps, cloud). Used by the smoke test and the
preview workflow (no Gemini needed), and handy as examples for `main.py make --spec`."""

GRID = {
    "format": "grid",
    "outro": "Tech Yatra ko subscribe karo, roz ek naya concept.",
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
    "outro": "Aise aur concepts ke liye Tech Yatra ko subscribe karo.",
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


GRID_AI = {
    "format": "grid",
    "subject": "ai",
    "seconds": 12,
    "brand": "Tech Yatra",
    "title_top": "AI BASICS",
    "title_bottom": "1 SCREEN MEIN",
    "subtitle": "LLM se Agent tak, sab ek jagah",
    "cta": "Save karo, AI interview mein kaam aayega",
    "tiles": [
        {"label": "LLM", "caption": "agla word predict", "anim": "tokens", "params": {"variant": "predict", "items": ["Main", "code", "likhta", "hoon"]}},
        {"label": "Token", "caption": "text ke tukde", "anim": "tokens", "params": {"items": ["Chat", "GPT", "is", "smart"]}},
        {"label": "Prompt", "caption": "sawaal do, jawab lo", "anim": "flow", "params": {"from": "You", "to": "LLM", "variant": "round_trip"}},
        {"label": "Embedding", "caption": "meaning ko numbers", "anim": "vector", "params": {}},
        {"label": "Vector DB", "caption": "milti-julti cheez", "anim": "vector", "params": {"text": "search"}},
        {"label": "RAG", "caption": "apne docs se jawab", "anim": "flow", "params": {"from": "Docs", "to": "LLM"}},
        {"label": "Neural Net", "caption": "layers mein seekhe", "anim": "neural", "params": {}},
        {"label": "Training", "caption": "data se seekhna", "anim": "loop", "params": {"text": "epoch"}},
        {"label": "Fine-tune", "caption": "apne kaam ke liye", "anim": "layers", "params": {"items": ["Base model", "+ your data", "Custom"]}},
        {"label": "Context", "caption": "ek baar kitna padhe", "anim": "badge", "params": {"text": "128K"}},
        {"label": "Hallucination", "caption": "confident par galat", "anim": "check", "params": {"text": "false"}},
        {"label": "AI Agent", "caption": "khud steps chalaye", "anim": "loop", "params": {"text": "tools"}},
    ],
}

GRID_DEVOPS = {
    "format": "grid",
    "subject": "devops",
    "seconds": 12,
    "brand": "Tech Yatra",
    "title_top": "DEVOPS",
    "title_bottom": "IN MOTION",
    "subtitle": "Code se production tak ka safar",
    "cta": "Save karo, DevOps interview se pehle dekhna",
    "tiles": [
        {"label": "git push", "caption": "push pe CI shuru", "anim": "flow", "params": {"from": "Git", "to": "CI"}},
        {"label": "CI/CD", "caption": "auto build, deploy", "anim": "pipeline", "params": {"items": ["Build", "Test", "Deploy"]}},
        {"label": "Docker image", "caption": "app + dependencies", "anim": "container", "params": {"text": "app:1.0"}},
        {"label": "docker run", "caption": "image se container", "anim": "flow", "params": {"from": "Image", "to": "Running"}},
        {"label": "Kubernetes", "caption": "load pe pods badhao", "anim": "scale", "params": {"variant": "up", "text": "1 to 3 pods"}},
        {"label": "Load Balancer", "caption": "traffic baanto", "anim": "balance", "params": {}},
        {"label": "Health check", "caption": "app zinda hai?", "anim": "pulse", "params": {"text": "200 OK"}},
        {"label": "Alerting", "caption": "down hua to alert", "anim": "pulse", "params": {"variant": "down", "text": "ALERT"}},
        {"label": "Cron job", "caption": "har 5 min chalao", "anim": "clock", "params": {"text": "*/5"}},
        {"label": "Secrets", "caption": "password code se bahar", "anim": "lock", "params": {"text": "KEY"}},
        {"label": "Rollback", "caption": "purana version wapas", "anim": "flow", "params": {"from": "v2", "to": "v1"}},
        {"label": "Redis cache", "caption": "DB tak mat jao", "anim": "cache", "params": {"variant": "hit", "text": "Redis"}},
    ],
}

GRID_CLOUD = {
    "format": "grid",
    "subject": "cloud",
    "seconds": 12,
    "brand": "Tech Yatra",
    "title_top": "CLOUD",
    "title_bottom": "CHEAT SHEET",
    "subtitle": "Azure, AWS, GCP: same concepts",
    "cta": "Save karo, cloud interview mein poochte hain",
    "tiles": [
        {"label": "Cloud models", "caption": "kaun kya sambhale", "anim": "layers", "params": {"items": ["SaaS", "PaaS", "IaaS"]}},
        {"label": "Deploy", "caption": "code cloud pe live", "anim": "cloud", "params": {"text": "Azure"}},
        {"label": "S3 / Blob", "caption": "files store karo", "anim": "cloud", "params": {"text": "S3"}},
        {"label": "CDN", "caption": "paas wale server se", "anim": "cache", "params": {"variant": "hit", "from": "User", "text": "CDN", "to": "Origin"}},
        {"label": "Auto scaling", "caption": "load pe servers badhe", "anim": "scale", "params": {"variant": "up"}},
        {"label": "Load Balancer", "caption": "traffic baanto", "anim": "balance", "params": {"text": "ALB"}},
        {"label": "Serverless", "caption": "sirf code, server nahi", "anim": "badge", "params": {"text": "fn()"}},
        {"label": "IAM", "caption": "kaun kya kar sake", "anim": "lock", "params": {"text": "IAM"}},
        {"label": "Restore", "caption": "backup se wapas", "anim": "cloud", "params": {"variant": "download", "text": "Backup"}},
        {"label": "Microservices", "caption": "chhote alag services", "anim": "split", "params": {}},
        {"label": "Region", "caption": "Mumbai = ap-south-1", "anim": "badge", "params": {"text": "ap-south-1"}},
        {"label": "Pay-as-you-go", "caption": "jitna use, utna bill", "anim": "pulse", "params": {"variant": "up", "text": "usage"}},
    ],
}

SPOTLIGHT_AI = {
    "format": "spotlight",
    "subject": "ai",
    "seconds_per_row": 3,
    "brand": "Tech Yatra",
    "title_top": "CHATGPT",
    "title_bottom": "JAWAB KAISE DETA HAI",
    "subtitle": "5 steps, bilkul simple",
    "cta": "Save karo aur dost ko bhejo",
    "rows": [
        {"label": "1. Tokenize", "meaning": "Aapka text chhote tokens mein tootta hai", "code": "\"Hi there\" -> [Hi][ there]", "anim": "tokens", "params": {"items": ["Hi", "there"]}},
        {"label": "2. Embeddings", "meaning": "Har token numbers ki list ban jaata hai", "code": "[0.12, -0.80, 0.33, ...]", "anim": "vector", "params": {}},
        {"label": "3. Transformer", "meaning": "Attention se poora context samajhta hai", "anim": "neural", "params": {}},
        {"label": "4. Next token", "meaning": "Sabse probable agla token chunta hai", "anim": "tokens", "params": {"variant": "predict", "items": ["I", "am", "fine"]}},
        {"label": "5. Repeat", "meaning": "Jawab poora hone tak yahi loop chalta hai", "anim": "loop", "params": {"text": "x N"}},
    ],
}

SPOTLIGHT_DEVOPS = {
    "format": "spotlight",
    "subject": "devops",
    "seconds_per_row": 3,
    "brand": "Tech Yatra",
    "title_top": "CI/CD",
    "title_bottom": "STEP BY STEP",
    "subtitle": "Push se production tak",
    "cta": "Save karo, pehli job mein kaam aayega",
    "rows": [
        {"label": "1. git push", "meaning": "Code GitHub pe bhejo", "code": "git push origin main", "anim": "flow", "params": {"from": "Local", "to": "GitHub"}},
        {"label": "2. Build", "meaning": "CI server code compile karta hai", "code": "dotnet build", "anim": "pipeline", "params": {"items": ["Restore", "Build"]}},
        {"label": "3. Test", "meaning": "Saare tests pass hone chahiye", "code": "dotnet test", "anim": "check", "params": {"text": "pass"}},
        {"label": "4. Docker image", "meaning": "App ko ek image mein pack karo", "code": "docker build -t api:1.0 .", "anim": "container", "params": {"text": "api:1.0"}},
        {"label": "5. Deploy", "meaning": "Image cluster ya cloud pe chalao", "code": "kubectl apply -f app.yaml", "anim": "cloud", "params": {"text": "K8s"}},
    ],
}

SPOTLIGHT_CLOUD = {
    "format": "spotlight",
    "subject": "cloud",
    "seconds_per_row": 3,
    "brand": "Tech Yatra",
    "title_top": "IaaS PaaS SaaS",
    "title_bottom": "FARAK SAMJHO",
    "subtitle": "Kaun kitna kaam sambhalta hai",
    "cta": "Save karo, interview mein zaroor poochenge",
    "rows": [
        {"label": "IaaS", "meaning": "Machine cloud ki, OS aur app tumhare", "code": "Azure VM, AWS EC2", "anim": "layers", "params": {"items": ["App", "OS", "VM"]}},
        {"label": "PaaS", "meaning": "Sirf code do, server platform sambhale", "code": "Azure App Service", "anim": "cloud", "params": {"text": "App"}},
        {"label": "SaaS", "meaning": "Bana banaya software, bas use karo", "code": "Gmail, Microsoft 365", "anim": "badge", "params": {"text": "Ready"}},
    ],
}

for _spec in (GRID, GRID2, SPOTLIGHT):
    _spec.setdefault("subject", "programming")

# Trending .NET topic: .NET 11 and C# 15, released Nov 10, 2026.
# Code lines follow Microsoft Learn's "What's new" pages.
SPOTLIGHT_NET11 = {
    "format": "spotlight",
    "subject": "programming",
    "seconds_per_row": 3,
    "brand": "Tech Yatra",
    "title_top": ".NET 11 + C# 15",
    "title_bottom": "5 NAYE FEATURES",
    "subtitle": "Nov 2026 release, sabse naya .NET",
    "cta": "Save karo, .NET interview mein kaam aayega",
    "rows": [
        {"label": "1. Union types", "meaning": "Ek type, kai options, compiler check kare", "code": "public union Pet(Cat, Dog, Bird);", "anim": "split", "params": {"text": "Pet", "items": ["Cat", "Dog", "Bird"]}},
        {"label": "2. Runtime Async", "meaning": "async ab runtime khud chalata hai", "code": "TargetFramework: net11.0", "anim": "flow", "params": {"from": "await", "to": "runtime"}},
        {"label": "3. Labeled break", "meaning": "Nested loop se seedha bahar", "code": "break outer;", "anim": "loop", "params": {"text": "outer"}},
        {"label": "4. Collection args", "meaning": "List banate hi capacity bhi do", "code": "[with(capacity: 10), .. values]", "anim": "tokens", "params": {"items": ["with()", "..values"]}},
        {"label": "5. Zstandard", "meaning": "Tez compression ab built-in", "code": "System.IO.Compression", "anim": "badge", "params": {"text": "zstd"}},
    ],
}

# The 3D "story" format: one concept, taught step by step, English voice-over.
STORY_STACK_HEAP = {
    "format": "story",
    "subject": "programming",
    "language": "english",
    "brand": "Tech Yatra",
    "title_top": "STACK vs HEAP",
    "title_bottom": "IN C#",
    "cta": "Save this before your next .NET interview",
    "hook": "Where does your C# variable actually live?",
    "outro": "Subscribe to Tech Yatra for one concept a day.",
    "zones": [
        {"id": "stack", "kind": "stack", "label": "STACK"},
        {"id": "heap", "kind": "pool", "label": "HEAP"},
    ],
    "steps": [
        {"caption": "Value types go on the stack", "code": "int age = 25;",
         "say": "When you write int age equals 25, the number goes straight onto the stack. It is small and very fast.",
         "actions": [{"do": "add", "id": "age", "zone": "stack", "label": "age = 25", "color": "green"}]},
        {"caption": "Assigning copies the value", "code": "int copy = age;",
         "say": "Assign it to another int and C# copies the value. Now there are two separate boxes.",
         "actions": [{"do": "copy", "from": "age", "id": "copy", "zone": "stack", "label": "copy = 25", "color": "teal"}]},
        {"caption": "Objects live on the heap", "code": "var user = new User();",
         "say": "Use new, and the object is created on the heap. The stack only keeps a reference that points to it.",
         "actions": [{"do": "add", "id": "obj", "zone": "heap", "label": "User", "shape": "cube", "color": "purple"},
                     {"do": "add", "id": "user", "zone": "stack", "label": "user", "color": "blue"},
                     {"do": "link", "from": "user", "to": "obj"}]},
        {"caption": "Two references, one object", "code": "var admin = user;",
         "say": "Copy the reference and nothing new is created. Both variables point to the same object, so a change shows in both.",
         "actions": [{"do": "add", "id": "admin", "zone": "stack", "label": "admin", "color": "orange"},
                     {"do": "link", "from": "admin", "to": "obj"},
                     {"do": "highlight", "id": "obj"}]},
        {"caption": "Method ends: stack is cleared", "code": "} // method returns",
         "say": "When the method returns, its stack frame is wiped at once. The object stays on the heap, with nothing pointing to it.",
         "actions": [{"do": "remove", "id": "admin"}, {"do": "remove", "id": "user"},
                     {"do": "remove", "id": "copy"}, {"do": "remove", "id": "age"},
                     {"do": "highlight", "id": "obj"}]},
        {"caption": "The garbage collector frees it", "code": "// GC runs on its own",
         "say": "Later, the garbage collector finds objects nobody points to, and frees that memory for you.",
         "actions": [{"do": "label", "id": "obj", "label": "no refs"}, {"do": "remove", "id": "obj"}]},
    ],
}

# name -> spec, rendered by scripts/smoke_test.py --cheatsheets
ALL = {
    "grid": GRID,
    "grid2": GRID2,
    "spotlight": SPOTLIGHT,
    "grid_ai": GRID_AI,
    "grid_devops": GRID_DEVOPS,
    "grid_cloud": GRID_CLOUD,
    "spot_ai": SPOTLIGHT_AI,
    "spot_devops": SPOTLIGHT_DEVOPS,
    "spot_cloud": SPOTLIGHT_CLOUD,
    "net11": SPOTLIGHT_NET11,
    "story_stack_heap": STORY_STACK_HEAP,
    # A real Hinglish script written by Gemini, kept to check layout changes without using Gemini.
    "story_linq_groupby": __import__("json").loads((__import__("pathlib").Path(__file__).parent / "samples" / "story_linq_groupby.json").read_text(encoding="utf-8")),
}


def _with_look(spec: dict, name: str) -> dict:
    from engine import looks

    return {**spec, "look": {"name": name, **looks.LOOKS[name]}}


# The same script in other rooms, to check every backdrop without using Gemini.
for _look in ("dark", "light", "indigo", "orange"):
    ALL[f"story_linq_{_look}"] = _with_look(ALL["story_linq_groupby"], _look)


def _sample(name: str) -> dict:
    import json
    from pathlib import Path

    return json.loads((Path(__file__).parent / "samples" / f"{name}.json").read_text(encoding="utf-8"))


# The hook card: the question in big text from the first frame, on a light and a dark look.
ALL["grid_hook"] = _with_look({**GRID, "hook": "SQL JOIN aur LINQ Join mein kya fark hai?"}, "light")
ALL["spot_hook"] = _with_look({**SPOTLIGHT, "hook": "SQL query kis order mein chalti hai?"}, "dark")

# A "top 3" list: three wide tiles stacked, with the hook card first.
ALL["grid_top3"] = _with_look({**GRID, "title_top": "TOP 3 LINQ", "title_bottom": "MISTAKES", "hook": "LINQ mein yeh 3 galti aap bhi karte ho?",
                               "tiles": GRID["tiles"][:3]}, "indigo")

# The two non-3D layouts, each in a look that suits it.
ALL["editor_linq"] = _with_look(_sample("editor_linq"), "dark")
ALL["versus_abstract_interface"] = _with_look(_sample("versus_abstract_interface"), "light")

# The flowchart and terminal layouts: one dark and one light room for the flowchart, and the
# terminal (always a dark shell) on a light room.
ALL["flowchart_jwt_login"] = _with_look(_sample("flowchart_jwt_login"), "indigo")
ALL["flowchart_jwt_light"] = _with_look(_sample("flowchart_jwt_login"), "light")
ALL["terminal_git_push"] = _with_look(_sample("terminal_git_push"), "orange")

# The layouts with their own page, each in one dark and one light or warm look.
for _layout, _looks in {"whiteboard": ("light", "indigo"), "archmap": ("dark", "light"), "bugfix": ("dark", "orange"),
                        "beforeafter": ("indigo", "light"), "chat": ("dark", "orange"),
                        "quiz": ("indigo", "light"), "mythfact": ("dark", "orange"), "timeline": ("light", "indigo"),
                        "stats": ("dark", "light"), "mindmap": ("orange", "indigo"),
                        "mobile": ("light", "indigo"), "devtools": ("dark", "orange"), "datatable": ("indigo", "light"),
                        "layers": ("indigo", "light"), "packet": ("dark", "orange"), "memory": ("dark", "light"),
                        "pods": ("indigo", "orange"), "datastruct": ("orange", "light"), "cloudcity": ("indigo", "dark"),
                        "breakfix": ("dark", "light"), "countdown": ("indigo", "orange")}.items():
    for _look in _looks:
        ALL[f"{_layout}_{_look}"] = _with_look(_sample(f"design_{_layout}"), _look)


# TEMPORARY (hook opening preview): a real queued Short's script, rendered in the owner's voice.
import json as _json
from pathlib import Path as _Path
ALL["real_linq_where_first"] = _json.loads((_Path(__file__).parent / "samples" / "real_linq_where_first.json").read_text(encoding="utf-8"))
