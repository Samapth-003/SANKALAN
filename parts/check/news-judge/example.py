from news_judge import Judge

judge = Judge(topics={"Interest rates": ["repo rate", "RBI"], "Health": ["vaccine", "hospital"]},
              trust={"official": ["Reserve Bank of India"], "high": ["BBC"], "low": ["Rumour Daily"]})
stories = [
    dict(title="RBI cuts repo rate by 25 basis points to 5 percent", source="Small Site", url="https://a.example/1", time="2026-12-30T10:00:00+05:30"),
    dict(title="RBI cuts repo rate by 25 basis points", source="BBC", url="https://b.example/2", time="2026-12-30T11:00:00+05:30"),
    dict(title="SHOCKING!! This vaccine secret: share before it is deleted", source="Rumour Daily", url="https://c.example/3"),
    dict(title="New vaccine reaches hospital in Pune", source="Small Site", url="https://a.example/4", time="2026-12-30T12:00:00+05:30"),
    dict(title="Film wins award", source="BBC", url="https://b.example/5", time="2026-12-30T12:00:00+05:30"),
]
for story in judge.sort(stories):
    print(f"{story['sort']:<10}{story['title']}\n          {'. '.join(story['why'])}.")
