# Story store

**Main role:** remembers which stories you already have, and deletes old ones by itself.

- One small JSON file, no database.
- Tells you which stories are new and which changed their words since the last time.
- Deletes each story a set number of days after its own day, at midnight in your time zone.

## Get it

    pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=parts/memory/story-store"

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/story-store.zip), or copy the one file `story_store.py` into your project.

Needs: Python 3.11 or newer. On Windows pip also installs `tzdata`; if you copy the file by hand, run `pip install tzdata`.

## Use it

```python
from story_store import Store

store = Store("stories.json", days=3, zone="Asia/Kolkata")
new, updated = store.add(stories)      # dicts with an id or a url
print(len(new), "new,", len(updated), "changed,", len(store.items), "kept")
```

A damaged file raises an error instead of being replaced by an empty one. Let only one program write to a file at a time. For a memory that answers questions, use [SMRITI](../smriti-ai).

Test: `python -m unittest` in this folder.
