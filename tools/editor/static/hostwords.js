'use strict';
// What runs a level's base-game and own-module enemies, in the words of the game the tools are set to: the texts of the
// Level Editor and the Enemy Maker name the HoD proxy (dxgi.dll), which OpenHoD doesn't have and doesn't need (it runs
// them itself). hostWords(text) puts OpenHoD there when that is the game; any other text stays as it is.
let hostIsOpenHoD = () => false;   // (set by the page: editor.js, enemies.js)
const HOST_WORDS = [
  [/\s+\(dxgi\.dll\)/g, ''],
  [/\s+\(needs\s+the\s+HoD\s+proxy\)/g, ''],
  [/\s+The\s+editor\s+and\s+the\s+Mod\s+Loader\s+put\s+the\s+proxy\s+next\s+to\s+the\s+game\./g, ''],
  [/,\s+which\s+the\s+editor\s+and\s+the\s+Mod\s+Loader\s+put\s+(?:(?:it\s+)?next\s+to\s+the\s+game|there)/g, ''],
  [/,?\s+on\s+both\s+recomps/g, ''],
  [/\(HoD\s+proxy,\s+no\s+build/g, '(no build'],
  [/with\s+the\s+HoD\s+proxy(?:\s+next\s+to\s+the\s+game)?/g, 'in OpenHoD'],
  [/(?:\b[Tt]he|\ba|\b[Tt]his\s+tools')\s+HoD\s+proxy(?:\s+next\s+to\s+the\s+game)?/g, 'OpenHoD'],
  [/need\s+the\s+proxy/g, 'need OpenHoD'],
  // (what only another game needs a game mod for: OpenHoD does it by itself)
  [/\s+\(in\s+a\s+game\s+other\s+than\s+OpenHoD\s[^)]*\)/g, ''],
  [/\s+In\s+a\s+game\s+other\s+than\s+OpenHoD\s[^.]*(?:\.|$)/g, ''],
];
const HOST_NAMES = /proxy|other\s+than\s+OpenHoD/i;
function hostWords(text) {
  if (!hostIsOpenHoD() || typeof text !== 'string' || !HOST_NAMES.test(text)) return text;
  return HOST_WORDS.reduce((t, [re, to]) => t.replace(re, to), text);
}
// The page's own texts marked data-hostwords (their text and tooltip), again whenever the game may have changed. A part marked
// data-other-game is shown only with another game than OpenHoD, and data-openhod-title is an element's tooltip on OpenHoD.
function hostWordsPage() {
  for (const el of document.querySelectorAll('[data-other-game]')) el.classList.toggle('hidden', hostIsOpenHoD());
  for (const el of document.querySelectorAll('[data-openhod-title]')) {
    if (el.otherTitle === undefined) el.otherTitle = el.title;
    el.title = hostIsOpenHoD() ? el.dataset.openhodTitle : el.otherTitle;
  }
  for (const el of document.querySelectorAll('[data-hostwords]')) {
    if (!el.hostTexts) {
      el.hostTexts = [];
      const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      while (w.nextNode()) if (HOST_NAMES.test(w.currentNode.nodeValue)) el.hostTexts.push([w.currentNode, w.currentNode.nodeValue]);
      el.hostTitle = el.title;
    }
    for (const [n, t] of el.hostTexts) n.nodeValue = hostWords(t);
    if (el.hostTitle) el.title = hostWords(el.hostTitle);
  }
}
