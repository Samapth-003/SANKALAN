# Theme switch

**Main role:** a button for light and dark mode that remembers the choice.

- Sets `data-mode="dark"` on the page. Your CSS decides the colours.
- `early.js` sets the mode before the page is drawn, so that it never flashes white.

## Get it

    npm install https://github.com/Samapth-003/SANKALAN/releases/download/parts/theme-switch.tgz

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/theme-switch.zip), or copy `theme-switch.js` into your website. It needs no other library and no build step.

## Use it

```js
import {themeSwitch} from './theme-switch.js';
themeSwitch(document.querySelector('#mode'), {onChange: dark => console.log(dark)});
```

With npm, write `from 'sankalan-theme-switch'` in place of the file name.

In your page: an empty `<button id="mode"></button>`, `<script src="early.js"></script>` in the head, and CSS such as `:root{--paper:#fff} :root[data-mode=dark]{--paper:#171717}`. If you change the option `store`, change the name in `early.js` too.

Try it: run `python -m http.server 8000` in this folder and open http://localhost:8000/example.html.
