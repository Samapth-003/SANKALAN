# Feed reader

**Main role:** gets the stories out of a news website that offers a feed (RSS or Atom).

- Gives title, address, text and time of each story, without HTML and without hidden characters.
- Reads only encrypted addresses (https), and refuses files that are too large or built to fill the memory.
- Cuts long texts at the end of a sentence.

## Get it

    pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=parts/extract/feed-reader"

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/feed-reader.zip), or copy the one file `feed_reader.py` into your project.

Needs: Python 3.11 or newer. No other package.

## Use it

```python
from feed_reader import read

for story in read("https://www.altnews.in/feed/"):
    print(story["time"], story["title"], story["url"], story["text"])
```

On the command line: `python feed_reader.py ADDRESS` prints JSON. `parse(body)` reads a feed that you already have.

For websites without a feed, for full articles and for PDF files, use [DRISHTI](../../../drishti). This part does not look at robots.txt, so check the terms of a website before you read it regularly.

Test: `python -m unittest` in this folder.
