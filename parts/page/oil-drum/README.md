# Oil drum

**Main role:** an animation that fills the waiting time while something loads.

- A black steel drum flips in like a coin, lands, and oil pours into it.
- For people who asked their device for less motion it shows one still picture.

## Get it

    npm install https://github.com/Samapth-003/SANKALAN/releases/download/parts/oil-drum.tgz

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/oil-drum.zip), or copy `oil-drum.js` into your website. It needs no other library and no build step.

## Use it

```js
import {oilDrum} from './oil-drum.js';
const stop = oilDrum(document.querySelector('canvas'));
await loadYourData(); stop();
```

With npm, write `from 'sankalan-oil-drum'` in place of the file name.

Give the `<canvas>` a width and a height in CSS; 270 pixels high looks best. The words BRENT and CRUDE OIL are in the file, in `draw` and `coin`.

Try it: run `python -m http.server 8000` in this folder and open http://localhost:8000/example.html.
