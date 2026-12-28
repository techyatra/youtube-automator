"""Search-led hashtags and tags (engine/packaging.py) and the subject rotation."""

import random
from pathlib import Path

import main
from engine import packaging
from engine.search_topics import for_prompt

OWN = [{"term": "linq", "views": 95}, {"term": "events in c#", "views": 65},
       {"term": "linq c# telugu", "views": 9}, {"term": "solid principles interview questions in c#", "views": 31}]


def test_topic_hashtags_name_the_topic():
    tags = packaging.pick_hashtags("LINQ GroupBy in C#? Interview mein galti", interview=True)
    assert tags[:3] == ["#linq", "#csharp", "#interviewquestions"]
    assert "#Shorts" in tags and len(tags) <= 5
    assert "#coding" not in tags and "#hindi" not in tags


def test_subject_tags_fill_in_when_topic_has_none():
    tags = packaging.pick_hashtags("Clean code naming rules", subject_tags=["#programming", "#csharp", "#dotnet"])
    assert tags[:2] == ["#csharp", "#dotnet"]


def test_description_keeps_text_and_replaces_hashtags():
    desc = "LINQ GroupBy samjho #linq.\nAlso: linq c#\n\n#Shorts #TechYatra #coding #hindi"
    out = packaging.set_hashtags(desc, ["#linq", "#csharp", "#Shorts"])
    assert out == "LINQ GroupBy samjho.\nAlso: linq c#\n\n#linq #csharp #Shorts"


def test_tags_add_real_search_terms_and_skip_noise():
    spec = {"title": "LINQ GroupBy? Sab galat karte hain", "description": "x\n\n#coding", "tags": ["linq groupby", "LINQ GroupBy"]}
    packaging.apply(spec, search_term="linq groupby", topic="LINQ GroupBy", root=None)
    assert spec["tags"][:2] == ["linq groupby", "linq groupby in hindi"]
    assert sum(t.lower() == "linq groupby" for t in spec["tags"]) == 1
    terms = packaging.matching_search_terms("LINQ GroupBy", OWN)
    assert terms == ["linq"]


def test_tags_stay_under_youtube_limit():
    tags = packaging.merge_tags([f"tag number {i} " * 5 for i in range(40)], [])
    assert sum(len(t) + 1 for t in tags) <= packaging.MAX_TAG_CHARS and len(tags) <= packaging.MAX_TAGS


def test_prompt_terms_drop_other_languages():
    terms = for_prompt(Path(main.ROOT))
    assert not any("telugu" in t or "tamil" in t or "tanpura" in t for t in terms)


def test_main_subject_may_repeat_once_others_never():
    niche = {"subjects": {"programming": {}, "ai": {}, "devops": {}}}
    settings = {"subjects": {"programming": 6, "ai": 2, "devops": 1}}
    random.seed(1)
    after_one = {main.choose_subject({"videos": [{"subject": "programming"}]}, settings, niche, None) for _ in range(200)}
    assert "programming" in after_one
    after_two = {main.choose_subject({"videos": [{"subject": "programming"}] * 2}, settings, niche, None) for _ in range(200)}
    assert "programming" not in after_two
    after_ai = {main.choose_subject({"videos": [{"subject": "ai"}]}, settings, niche, None) for _ in range(200)}
    assert "ai" not in after_ai
