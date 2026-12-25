// Browser regression checks for the pages in site/ and site/try.js.
// Run: node scripts/test_site_pages.js   (needs Node and Playwright with Chromium)
// Exit 0 = all checks pass, 1 = a check failed, 2 = cannot run (no Playwright).
// Kept outside site/ so it is never published. Added for PR #791 (review of 315655e).
const path = require('path');
let chromium;
try { ({ chromium } = require('playwright')); } catch {
  console.log('UNINTERPRETABLE: playwright is not installed, so no page was checked');
  process.exit(2);
}
const SITE = path.resolve(__dirname, '..', 'site');
const url = f => 'file://' + path.join(SITE, f);
// hud.html eyebrow as it rendered before the index.html redesign (c403ed6). index.html
// styles must not reach it.
const HUD_EYEBROW = ['15px', 'none', 'normal', '"IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace'];

(async () => {
  const b = await chromium.launch();
  const out = [];
  const ok = (n, c) => out.push((c ? 'PASS ' : 'FAIL ') + n);
  const p = await b.newPage();

  // Command builder (try.js)
  await p.goto(url('index.html'));
  const st = () => p.evaluate(() => {
    const g = id => document.getElementById(id);
    return { cmd: g('cmd').textContent, hid: g('cmd').hidden, dis: g('copy').disabled,
      msg: g('msg').textContent, v: g('version').value, path: g('path').value };
  });
  let s = await st();
  ok('builder starts blank: Copy disabled, command hidden, one message',
    s.dis && s.hid && s.cmd === '' && s.msg === 'Enter a version like 2.1.332.');
  await p.fill('#path', 'C:/workspace/my-project'); await p.fill('#version', '2.1.348'); s = await st();
  ok('Claude Code command', !s.dis && !s.hid && s.msg === '' &&
    s.cmd === "python ./advantage.py delta claude-code --since 2.1.348 --against 'C:/workspace/my-project'");
  await p.selectOption('#host', 'pi'); s = await st();
  ok('Pi keeps the path and asks for a Pi-style version',
    s.dis && s.hid && s.path === 'C:/workspace/my-project' && s.msg === 'Enter a version like 1.9.1.');
  await p.fill('#version', '1.9.1'); s = await st();
  ok('Pi command', !s.dis && s.cmd.includes('delta pi --since 1.9.1'));
  await p.selectOption('#host', 'claude-code'); s = await st();
  ok('switching back restores the Claude Code version', s.v === '2.1.348' && !s.dis);
  await p.selectOption('#shell', { index: 1 }); await p.fill('#path', "./it's"); s = await st();
  ok('Bash quoting of a single quote', s.cmd.endsWith("'./it'\\''s'"));
  await p.fill('#path', '"x"'); s = await st();
  ok('a quoted path is blocked', s.dis && s.hid);

  await p.selectOption('#shell', { index: 0 }); await p.fill('#path', 'C:\\My Folder\\'); s = await st();
  ok('PowerShell: a trailing backslash is dropped', s.cmd.endsWith("--against 'C:\\My Folder'"));
  await p.fill('#path', 'C:\\'); s = await st();
  ok('PowerShell: a drive root keeps its backslash', s.cmd.endsWith("--against 'C:\\'"));
  await p.fill('#path', './a\u201Bb'); s = await st();
  ok('a quotation mark PowerShell would act on is blocked', s.dis && s.hid);

  // Claude Code ships its "You should know" notes off, so whoever installs a mod that relays them must be told
  const enable = '/plugin enable cc-plugin-you-should-know@builtin';
  for (const f of ['mods/tips-anywhere/README.md', 'mods/binnacle-hud/README.md', 'site/hud.html'])
    ok(`${f} says how to turn the notes on`,
      require('fs').readFileSync(require('path').join(__dirname, '..', f), 'utf8').includes(enable));
  // On older versions the mods install without an error and then do nothing, and Tips Anywhere needs the phone connected
  const read = f => require('fs').readFileSync(require('path').join(__dirname, '..', f), 'utf8');
  for (const f of ['mods/tips-anywhere/README.md', 'mods/binnacle-hud/README.md', 'site/hud.html'])
    ok(`${f} asks for the version mods need, with no route for older ones`,
      /2\.1\.287 or later is required/.test(read(f)) && !/2\.1\.275|older Claude Code, run/.test(read(f)));
  // In a cloud session Claude Code stores the notes where neither mod looks (seen on 2.1.357)
  for (const f of ['mods/tips-anywhere/README.md', 'mods/binnacle-hud/README.md', 'site/hud.html', 'README.md'])
    ok(`${f} says heads-ups do not work in cloud sessions`, /cloud session/.test(read(f)));
  // /clear is how a reader stops old Memory, and it also empties the HUD without asking (#787)
  for (const f of ['README.md', 'site/index.html', 'site/hud.html']) {
    const parts = read(f).split(/(?:run|use) (?:`|<code>)\/clear(?:`|<\/code>)/);
    ok(`${f} says to copy out Log and Memory before it suggests /clear, and that the HUD ends up empty`,
      parts.length > 1 && parts.slice(1).every((t, i) => /first copy out any Log thoughts and Memory draft lines[^]{0,80}$/.test(parts[i])
        && /^\. Either one gives you an empty HUD/.test(t)));
  }
  // Fullscreen and 110 columns are rules of the terminal; Claude Desktop draws the panel without them (MRB-373)
  for (const f of ['README.md', 'site/hud.html', 'mods/binnacle-hud/README.md'])
    ok(`${f} ties the 110-column rule to the terminal`,
      read(f).split('110 columns').slice(0, -1).every(t => /terminal[^]{0,140}$/.test(t)));
  ok('the HUD README does not say the whole Claude app lacks the panel', !/(^|\n)The Claude app does not draw the panel/.test(read('mods/binnacle-hud/README.md')));
  // Instructions from #783 and #787 that this copy branch started without
  for (const t of ['Since v4.5.0, the cursor then goes to the HUD field', '**`/clear` empties the HUD. Before you run it, copy out',
    'gives the prompt any character that has no button in the HUD', 'The Log lasts until you leave the session or run `/clear`'])
    ok(`the HUD README keeps "${t.slice(0, 48)}"`, read('mods/binnacle-hud/README.md').includes(t));
  ok('Tips Anywhere says how to open the session on the phone', read('mods/tips-anywhere/README.md').includes('run `/remote-control`'));

  // Text-only zoom: a reader who doubles the text size must not have to scroll sideways
  for (const page of ['index.html', 'hud.html']) {
    await p.setViewportSize({ width: 1280, height: 900 }); await p.goto(url(page));
    const r = await p.evaluate(() => {
      const size = () => parseFloat(getComputedStyle(document.querySelector('.eyebrow')).fontSize);
      const before = size();
      document.documentElement.style.fontSize = '200%';
      return { over: document.documentElement.scrollWidth - innerWidth, grew: size() / before };
    });
    ok(`${page}: no sideways scrolling at 200% text size`, r.over <= 0);
    if (page === 'index.html') ok('index.html: small labels grow with the text size', r.grew > 1.9);
  }

  // The same at phone and tablet width. body hides sideways overflow, so text can be cut off with
  // no scrollbar: measure where each line of text and each picture ends, with every step and detail open.
  const cutOff = pg => pg.evaluate(() => {
    document.querySelectorAll('details').forEach(d => { d.open = true; });
    document.querySelectorAll('#ship-it .step').forEach(s => { s.hidden = false; });
    const W = document.documentElement.clientWidth, out = [];
    const scrolls = e => { for (; e && e !== document.body; e = e.parentElement) if (/auto|scroll/.test(getComputedStyle(e).overflowX)) return true; return false; };
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let t; (t = walk.nextNode());) {
      const e = t.parentElement;
      if (!t.data.trim() || e.closest('.skip,script,style,noscript,svg') || scrolls(e)) continue;
      // A word at a time, because the space a line ends on may hang past the edge unseen
      for (const m of t.data.matchAll(/\S+/g)) {
        const g = document.createRange(); g.setStart(t, m.index); g.setEnd(t, m.index + m[0].length);
        if ([...g.getClientRects()].some(q => q.right > W + 0.5)) { out.push(m[0]); break; }
      }
    }
    document.querySelectorAll('svg:not(.sprite),img,input,select,button').forEach(e => {
      if (!scrolls(e) && e.getBoundingClientRect().right > W + 0.5) out.push(e.tagName);
    });
    return out;
  });
  for (const page of ['index.html', 'hud.html']) for (const w of [320, 360, 390, 768, 1024, 1280]) {
    await p.setViewportSize({ width: w, height: 844 }); await p.goto(url(page));
    await p.evaluate(() => { document.documentElement.style.fontSize = '200%'; });
    const cut = await cutOff(p);
    ok(`${page} ${w}px: nothing is cut off at 200% text size${cut.length ? ' ' + JSON.stringify(cut.slice(0, 5)) : ''}`, !cut.length);
  }

  await p.setViewportSize({ width: 768, height: 844 }); await p.goto(url('hud.html'));
  const split = await p.evaluate(() => [...document.querySelectorAll('.plate td code')]
    .filter(c => !/\s/.test(c.textContent) && c.getClientRects().length && c.offsetHeight > 1.9 * parseFloat(getComputedStyle(c).fontSize) * 1.6).map(c => c.textContent));
  ok(`hud.html 768px: no code name is split across lines in a table${split.length ? ' ' + JSON.stringify(split) : ''}`, !split.length);
  await p.setViewportSize({ width: 320, height: 844 }); await p.goto(url('index.html'));
  ok('index.html 320px at 200% text: the recorded counts stay inside their box', await p.evaluate(() => {
    document.documentElement.style.fontSize = '200%';
    const c = document.querySelector('.counts'), b = c.getBoundingClientRect().bottom;
    return [...c.children].every(x => x.getBoundingClientRect().bottom <= b + 0.5);
  }));

  // A visitor who lands on either page learns what this is and gets back to it without an install
  const HOSTS = 'Open-source tools for Claude Code and Pi';
  for (const page of ['index.html', 'check-demo.html']) {
    await p.setViewportSize({ width: 390, height: 844 }); await p.goto(url(page));
    const seen = await p.evaluate(h => {
      const e = [...document.querySelectorAll('p,p span')].find(x => x.textContent === h);
      const name = document.querySelector('.lockup-horizontal[aria-label="MRBINNACLE / skills"], .back a');
      return [e, name].every(x => x && x.getBoundingClientRect().height > 0 && x.getBoundingClientRect().bottom < innerHeight / 3);
    }, HOSTS);
    ok(`${page} 390px: the name and the supported hosts are at the top of the first screen`, seen);
  }
  for (const text of ['MRBINNACLE / skills', 'See what else MRBINNACLE / skills does']) {
    await p.goto(url('check-demo.html')); const link = p.getByRole('link', { name: text });
    if (await link.count()) await link.first().click();
    ok(`check-demo: "${text}" leads to the landing page`, p.url() === url('index.html'));
  }

  // Advantage: the skill first, then the raw report, in the same words in both places
  const words = t => t.replace(/<[^>]+>|\*\*/g, '').replace(/[\u201C\u201D]/g, '"').replace(/\u2019/g, "'").replace(/\s+/g, ' ');
  const START = 'Start here: Install the skill and ask it to "just look". It looks for changes in Claude Code that matter to your project and shows you where they might apply. If it finds none, it says so.';
  const RAW = "Raw report, no install: lists the changes and any names that match your files. It doesn't judge whether they matter to you.";
  const INSTALL = '/plugin install mrbinnacle-engineering --marketplace https://github.com/MrBinnacle/skills.git';
  const ASK = '/mrbinnacle-engineering:binnacle-advantage just look, since 2.1.332';
  for (const f of ['README.md', 'site/index.html']) {
    const t = words(read(f)), at = [START, INSTALL, ASK, RAW, 'curl -fLO'].map(x => t.indexOf(x));
    ok(`${f}: Advantage starts with the skill and its commands, then the raw report`, at.every((x, i) => x >= 0 && (!i || x > at[i - 1])));
  }

  // Layout at phone to desktop widths
  for (const w of [360, 390, 880, 1280]) {
    await p.setViewportSize({ width: w, height: 900 });
    for (const page of ['index.html', 'hud.html']) {
      await p.goto(url(page));
      const r = await p.evaluate(() => ({
        sw: document.documentElement.scrollWidth, vw: innerWidth,
        heads: [...document.querySelectorAll('.site-head .head-link')].map(a => {
          const b = a.getBoundingClientRect();
          return getComputedStyle(a).display !== 'none' && b.width > 0 && b.right <= innerWidth + 0.5;
        }),
        eb: [...document.querySelectorAll('.eyebrow')].map(e => {
          const c = getComputedStyle(e); return [c.fontSize, c.textTransform, c.letterSpacing, c.fontFamily];
        }),
      }));
      ok(`${page} ${w}px: no horizontal overflow`, r.sw <= r.vw);
      ok(`${page} ${w}px: header links visible and on screen`, r.heads.length > 0 && r.heads.every(Boolean));
      if (page === 'hud.html')
        ok(`hud.html ${w}px: eyebrow keeps its own style`,
          r.eb.length > 0 && r.eb.every(e => JSON.stringify(e) === JSON.stringify(HUD_EYEBROW)));
    }
  }

  await p.setViewportSize({ width: 1280, height: 900 }); await p.goto(url('index.html'));
  const m = await p.evaluate(() => [...document.querySelectorAll('a.jump')]
    .map(a => getComputedStyle(a).marginTop + '/' + getComputedStyle(a).marginBottom));
  ok('.jump has no negative margin', m.length > 0 && m.every(x => !x.includes('-')));

  for (const w of [320, 390, 768, 1024, 1280, 1440]) {
    await p.setViewportSize({ width: w, height: 900 });
    const c = await p.evaluate(() => [...document.querySelectorAll('#binnacle-discovery .parts code')].every(c => {
      const li = c.closest('li').getBoundingClientRect();
      return [...c.getClientRects()].every(r => r.left >= li.left - 0.5 && r.right <= li.right + 0.5);
    }));
    ok(`Discovery code stays inside its card at ${w}px`, c);
  }

  // The two no-install demos: what a visitor can do on a phone and on a desktop
  const PROMPT = read('README.md').match(/```text\n(Find the passing check[^]*?)\n```/)[1];
  for (const [w, h] of [[390, 844], [1280, 900]]) {
    const ctx = await b.newContext({ viewport: { width: w, height: h } });
    const d = await ctx.newPage(); const errs = []; const reqs = [];
    d.on('pageerror', e => errs.push(e.message)); d.on('request', r => { if (/^https?:/.test(r.url())) reqs.push(r.url()); });
    await d.addInitScript(() => { window.copied = null; Object.defineProperty(navigator, 'clipboard', { value: { writeText: async t => { window.copied = t; } } }); });
    await d.goto(url('check-demo.html'));
    ok(`check-demo ${w}px: opens on a check that passes when nothing was reported`,
      (await d.$$eval('#rows tbody tr', r => r.map(x => x.textContent))).some(x => /nothing reported.*pass \(wrong\)$/.test(x)));
    const seen = [];
    for (const n of [0, 1, 2]) {
      await d.click(`.tabs button[data-p="${n}"]`); const orig = await d.textContent('#verdict');
      await d.focus('.ver button[data-v="fix"]'); await d.keyboard.press('Enter');
      const rows = await d.$$eval('#rows tbody tr', r => r.map(x => [x.cells[1].textContent, x.cells[2].textContent]));
      seen.push(/^Passed \d of \d inputs that should fail\.$/.test(orig) && rows.every(([a, c]) => a === c)
        && rows.some(([a]) => a === 'pass') && rows.some(([a]) => a === 'fail'));
    }
    ok(`check-demo ${w}px: each original lets a failure through; each repair gets every row right`, seen.every(Boolean));
    for (const id of ['#copy2', '#copy']) {
      await d.evaluate(() => { window.copied = null; }); await d.click(id);
      ok(`check-demo ${w}px: ${id} copies the README prompt exactly`, await d.evaluate(() => window.copied) === PROMPT);
    }
    await d.evaluate(() => { navigator.clipboard.writeText = () => Promise.reject(new Error('refused')); document.execCommand = () => false; });
    await d.click('#copy');
    ok(`check-demo ${w}px: a refused copy says so and leaves the prompt readable`,
      /^Copy failed/.test(await d.textContent('#copied')) && await d.isVisible('#promptShow'));
    ok(`check-demo ${w}px: no sideways scroll`, await d.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await d.goto(url('skill-harness-demo.html'));
    ok(`skill-harness-demo ${w}px: the question comes before the answer`,
      await d.isVisible('#ask') && !/never came up|Neither arm ran/.test(await d.innerText('main')));
    await d.focus('#ask'); await d.keyboard.press('Enter');
    ok(`skill-harness-demo ${w}px: Enter opens the recorded verdict`, await d.isVisible('#answer') && /CANT_TELL_YET[^]*never came up[^]*cannot show that it protected/.test(await d.textContent('#answer')));
    ok(`skill-harness-demo ${w}px: no sideways scroll`, await d.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    ok(`demos ${w}px: no script error and no request to another host`, !errs.length && !reqs.length);
    await ctx.close();
  }
  const plain = await b.newContext({ javaScriptEnabled: false }); const n = await plain.newPage();
  await n.goto(url('check-demo.html')); ok('check-demo without JavaScript: the prompt can still be read', await n.isVisible('#prompt'));
  await n.goto(url('skill-harness-demo.html')); ok('skill-harness-demo without JavaScript: the result and its limit can still be read', /CANT_TELL_YET[^]*Neither arm ran/.test(await n.innerText('main')));

  await b.close();
  console.log(out.join('\n'));
  const failed = out.filter(l => l.startsWith('FAIL')).length;
  console.log(failed ? `REJECTED: ${failed} of ${out.length} checks failed` : `PASS: ${out.length} checks`);
  process.exit(failed ? 1 : 0);
})();
