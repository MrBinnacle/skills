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
  const m = await p.evaluate(() => [...document.querySelectorAll('a.go,a.jump')]
    .map(a => getComputedStyle(a).marginTop + '/' + getComputedStyle(a).marginBottom));
  ok('.go and .jump have no negative margin', m.length > 0 && m.every(x => !x.includes('-')));

  for (const w of [320, 390, 768, 1024, 1280, 1440]) {
    await p.setViewportSize({ width: w, height: 900 });
    const c = await p.evaluate(() => [...document.querySelectorAll('#binnacle-discovery .parts code')].every(c => {
      const li = c.closest('li').getBoundingClientRect();
      return [...c.getClientRects()].every(r => r.left >= li.left - 0.5 && r.right <= li.right + 0.5);
    }));
    ok(`Discovery code stays inside its card at ${w}px`, c);
  }

  // The two no-install demos: what a visitor can do on a phone and on a desktop
  const PROMPT = read('README.md').match(/```text\n(Pick a passing check[^]*?)\n```/)[1];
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
