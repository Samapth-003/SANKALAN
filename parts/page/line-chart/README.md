# Line chart

**Main role:** draws values over days, such as a price, as a line.

- A scale with round numbers, dates, and the value under the cursor.
- Follows the size and the colours of your page, and describes itself to screen readers.

## Get it

    npm install https://github.com/Samapth-003/SANKALAN/releases/download/parts/line-chart.tgz

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/line-chart.zip), or copy `line-chart.js` into your website. It needs no other library and no build step.

## Use it

```js
import {lineChart} from './line-chart.js';
lineChart(document.querySelector('svg'), [['2026-12-28', 84.0], ['2026-12-29', 83.2], ['2026-12-30', 84.1]], {unit: '$', label: 'Oil price'});
```

With npm, write `from 'sankalan-line-chart'` in place of the file name.

Give the `<svg>` a width and a height in CSS. Colours: `--line` and `--grid`. The function returns another one that removes the chart. Days are placed at equal distances, so a weekend leaves no gap.

Try it: run `python -m http.server 8000` in this folder and open http://localhost:8000/example.html. Test: `node --test`.
