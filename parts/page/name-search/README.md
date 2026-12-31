# Name search

**Main role:** finds a company, a person or any other name while someone types.

- Finds codes, the start of a name, single words and initials, best match first.
- Still finds the name when it is spelled slightly wrong, and says so.
- Works with the arrow keys, Enter and Escape.

## Get it

    npm install https://github.com/Samapth-003/SANKALAN/releases/download/parts/name-search.tgz

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/name-search.zip), or copy `name-search.js` into your website. It needs no other library and no build step.

## Use it

```js
import {searchBox} from './name-search.js';
const companies = [{name: 'Infosys', codes: ['INFY', '500209']}, {name: 'Reliance Industries', codes: ['RELIANCE']}];
searchBox(document.querySelector('#find'), document.querySelector('#found'), companies, chosen => console.log(chosen));
```

With npm, write `from 'sankalan-name-search'` in place of the file name.

`nameSearch(entries)` gives only the search, without a page, and also runs in Node: `nameSearch(companies)('infosis').hits`.

Try it: run `python -m http.server 8000` in this folder and open http://localhost:8000/example.html. Test: `node --test`.
