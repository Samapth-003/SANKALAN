# Read marks

**Main role:** shows which stories a person has already read, without registration.

- An envelope on each story: closed is unread, open is read. Pressing it changes it.
- A story becomes read when the cursor rests on its headline for a moment, or when it is opened. The text under it does not count.
- Kept in the browser only.

## Get it

    npm install https://github.com/Samapth-003/SANKALAN/releases/download/parts/read-marks.tgz

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/read-marks.zip), or copy `read-marks.js` into your website. It needs no other library and no build step.

## Use it

```js
import {readMarks} from './read-marks.js';
const marks = readMarks(document.querySelector('main'));
marks.draw();              // after you add stories
marks.keep(idsThatExist);  // forget stories that are gone
```

With npm, write `from 'sankalan-read-marks'` in place of the file name.

Each story needs `data-id`, and its headline `data-headline`: `<article data-id="1"><h2><a data-headline href="…">Title</a></h2></article>`. Read stories get the class `seen`, for your CSS.

Try it: run `python -m http.server 8000` in this folder and open http://localhost:8000/example.html.
