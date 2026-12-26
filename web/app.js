'use strict';
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const paths = {
  grid: 'M3 4q0-1 1-1h5q1 0 1 1v5q0 1-1 1H4q-1 0-1-1z M14 4q0-1 1-1h5q1 0 1 1v5q0 1-1 1h-5q-1 0-1-1z M3 15q0-1 1-1h5q1 0 1 1v5q0 1-1 1H4q-1 0-1-1z M14 15q0-1 1-1h5q1 0 1 1v5q0 1-1 1h-5q-1 0-1-1z',
  history: 'M3 11a9 9 0 1 1 2.2 7M3 5v6h6m3-4v5l3.5 2',
  shield: 'M12 2 3.5 5v6c0 5.5 4.2 9.2 8.5 11 4.3-1.8 8.5-5.5 8.5-11V5z M8.5 11.8l2.6 2.6 4.8-5',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3.05 3.05 0 1 1 5.2 2.2Q12 12.6 12 14m0 3h.01',
  plus: 'M5 12h14M12 5v14',
  minus: 'M5 12h14',
  fit: 'M3 5v14M21 5v14M6 12h12M9 9l-3 3 3 3m6-6 3 3-3 3',
  expand: 'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  shrink: 'M9 3v6H3m12-6v6h6m0 6h-6v6m-6 0v-6H3',
  left: 'm15 6-6 6 6 6',
  right: 'm9 6 6 6-6 6',
  close: 'm6 6 12 12M6 18 18 6',
  check: 'm5 12 4 4 10-10',
  ok: 'M23 12a11 11 0 1 1-22 0 11 11 0 1 1 22 0ZM7 12l3 3 6-6',
  upload: 'M12 16V3M7 8l5-5 5 5M3 15v4q0 2 2 2h14q2 0 2-2v-4',
  swap: 'M4 7h16m-4-4 4 4-4 4M20 17H4m4-4-4 4 4 4',
  sample: 'M3 6c0-1 .8-2 2-2h5l2 3h7q2 0 2 2v9q0 2-2 2H5q-2 0-2-2z M10 11l5 2.8-5 2.8z',
  file: 'M5 4q0-2 2-2h7l5 5v13q0 2-2 2H7q-2 0-2-2z M14 2v6h5M9 12h6m-6 4h6',
  down: 'M12 3v12m-5-5 5 5 5-5M4 16v3q0 2 2 2h12q2 0 2-2v-3',
  crop: 'M6 3v13q0 2 2 2h13M3 6h13q2 0 2 2v13M10 14l10-10',
  trash: 'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7',
  pause: 'M8 4v16M16 4v16',
  play: 'M7 4v16l13-8z',
  alert: 'M12 3 2 21h20zM12 10v4m0 3h.01',
  refresh: 'M3 11a9 9 0 1 1 2.2 7M3 5v6h6',
  eye: 'M2 12q10-16 20 0-10 16-20 0ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
};
const icon = (k) =>
  '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="' + paths[k] + '"/></svg>';
$$('[data-icon]').forEach((i) => (i.outerHTML = icon(i.dataset.icon)));
const pdf =
  '<svg class="pdf" viewBox="0 0 40 48" fill="none" aria-hidden="true"><path d="M5 5q0-4 4-4h16l11 11v31q0 4-4 4H9q-4 0-4-4z" fill="#FFEBE9" stroke="#f6b6b0"/><path d="M25 1v8q0 3 3 3h8" fill="#ffb0a9"/><path d="M12 16h13m-13 5h17" stroke="#f5837c" stroke-width="2" stroke-linecap="round"/><rect y="26" width="32" height="15" rx="3.5" fill="#e95650"/><text x="5" y="37.3" fill="white" font-weight="bold" font-size="10.5" font-family="Arial">PDF</text></svg>';
const label = {
  reading: '正在导入',
  sampling: '生成样卷',
  sample: '样卷待确认',
  running: '批量生成中',
  stopping: '暂停中',
  paused: '已暂停',
  failed: '导入异常',
  complete: '已完成',
};
const tagName = (t) => job.fields.find((f) => f.tag === t)?.label || t;
const pageOf = (t) => job.fields.find((f) => f.tag === t)?.page || 1;
const clean = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (k) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[k],
  );
const query = (data) => '?' + new URLSearchParams(data);
const isPriority = (s) =>
  /条码|未能|不符|相邻|题号|未定位|不稳|贴近外框|未检测到笔迹|选框边缘|超出右/.test(s);
const priority = (a) => a?.some(isPriority);
let defaultName = '',
  templates = [],
  pages = 2,
  blank = false;
let job = null,
  title = defaultName,
  template = 'base',
  tags = [],
  sid = '',
  page = 1,
  zoom = 1,
  source = '',
  poll,
  notice,
  view = 'home',
  filter = 'all',
  search = '',
  reading = false,
  proof = null,
  proofSeq = 0;
let savedExample = null;
let dialog = $('#dialog');
function toast(txt) {
  clearTimeout(notice);
  let el = $('#notice');
  el.textContent = txt;
  el.hidden = false;
  notice = setTimeout(() => (el.hidden = true), 3600);
}
function modal(heading, body, kind = '') {
  dialog.className = kind;
  dialog.innerHTML =
    '<div class="row dialog-head"><h2>' +
    clean(heading) +
    '</h2><button data-action="close" class="square" aria-label="关闭">' +
    icon('close') +
    '</button></div><div class="dialog-body">' +
    body +
    '</div>';
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
function fail(e) {
  if (dialog.open) {
    let el = $('#dialog .error');
    if (!el) {
      el = document.createElement('p');
      el.className = 'error note fail';
      $('.dialog-body').append(el);
    }
    el.textContent = e.message;
    el.scrollIntoView({ block: 'nearest' });
  } else toast(e.message);
}
async function request(url, body) {
  const r = await fetch(
    url,
    body
      ? {
          method: 'POST',
          headers: { 'X-Moxu': '1' },
          body: body instanceof Blob ? body : JSON.stringify(body),
        }
      : {},
  );
  const data = await r.json();
  if (!r.ok) throw Error(data.error || '操作未完成，请重试');
  return data;
}
const act = (cmd, extra = {}) => request('/action', { cmd, id: job?.id, sid, ...extra });
const btn = (action, text, ico = '', cls = 'btn', extra = '') =>
  '<button type="button" class="' +
  cls +
  '" data-action="' +
  action +
  '" ' +
  extra +
  '>' +
  (ico ? icon(ico) : '') +
  text +
  '</button>';
const row = (a, b) => '<div class="row">' + a + b + '</div>';
const steps = (n) =>
  ($('#steps').innerHTML = ['导入试卷', '样卷复核', '批量导出']
    .map(
      (x, i) =>
        '<div class="step ' +
        (i === n ? 'active' : i < n ? 'past' : '') +
        '"><b>' +
        (i < n ? icon('check') : i + 1) +
        '</b>' +
        x +
        '</div>',
    )
    .join('<i></i>'));
const item = (c, v) => '<div><strong>' + v + '</strong>' + c + '</div>';
const progress = (p) =>
  '<div class="progress"><div ' +
  (p === null ? 'class="busy"' : 'style="width:' + p + '%"') +
  '></div></div>';
function sizePaper() {
  const panel = $('#paperwrap'),
    w = panel.clientWidth - (innerWidth <= 570 ? 20 : 40),
    h = panel.clientHeight - 31;
  const ratio = $('#paper').naturalWidth / $('#paper').naturalHeight || 595.28 / 841.89;
  const width = Math.max(40, Math.min(w, h * ratio)) * zoom;
  const img = $('#paper');
  img.style.width = width + 'px';
  img.style.height = width / ratio + 'px';
  $('#zoom').textContent = Math.round(zoom * 100) + '%';
  $('[data-action=minus]').disabled = zoom <= 0.5;
  $('[data-action=plus]').disabled = zoom >= 3;
}
$('#paper').onload = sizePaper;
new ResizeObserver(sizePaper).observe($('#paperwrap'));
function preview(reset = false) {
  let base = { template };
  const isExample = !job && template === 'base';
  if (isExample && !blank) base.filled = 1;
  $('#swapView').hidden = !isExample;
  $('#swapView').textContent = blank ? '预览效果' : '查看空白';
  if (job && sid && sid in job.done) base = { id: job.id, sid, v: job.rev[sid] };
  const url = '/page' + query(base);
  if (source === url && !reset && base.sid)
    $('#mode').textContent = job.phase === 'sample' ? '样卷' : '学号 ' + sid;
  if (source !== url || reset) {
    source = url;
    page = 1;
    zoom = 1;
    $('#mode').textContent = base.sid
      ? job.phase === 'sample'
        ? '样卷'
        : '学号 ' + sid
      : base.filled
        ? '示例效果'
        : '空白模板';
    $('#mode').classList.toggle('good', !!base.sid || !!base.filled);
    $('#rail').innerHTML = Array.from(
      { length: pages },
      (_, i) =>
        '<button aria-label="第 ' +
        (i + 1) +
        ' 页" data-action="page" data-num="' +
        (i + 1) +
        '"><img alt="" draggable="false" src="' +
        url +
        '&page=' +
        (i + 1) +
        '&width=150"><span>' +
        (i + 1) +
        '</span></button>',
    ).join('');
    showPage(1);
  }
}
function showPage(n) {
  page = Math.max(1, Math.min(pages, n));
  const rail = $('#rail'),
    sel = rail.children[page - 1];
  if (!sel) return;
  [...rail.children].forEach((el) => el.classList.toggle('active', el === sel));
  const pos = sel.getBoundingClientRect(),
    box = rail.getBoundingClientRect();
  if (pos.bottom > box.bottom || pos.top < box.top) rail.scrollTop += pos.top - box.top - 20;
  $('#number').innerHTML = page + ' <em>/</em> ' + pages;
  $('[data-action=prev]').disabled = page === 1;
  $('[data-action=next]').disabled = page === pages;
  let paper = $('#paper');
  paper.src = source + '&page=' + page + '&width=1500';
  paper.alt = '第 ' + page + ' 页';
  $('#paperwrap').scrollTo(0, 0);
  sizePaper();
}
function switchNav(key) {
  view = key;
  $('#desk').hidden = key !== 'home';
  $('#records').hidden = key !== 'records';
  $('#workshop').hidden = key !== 'library';
  for (const id of ['home', 'history', 'library'])
    $('#' + id).classList.toggle('on', (key === 'records' ? 'history' : key) === id);
  window.scrollTo(0, 0);
}
function showDesk() {
  switchNav('home');
}
function reset(key = 'base') {
  const info = templates.find((t) => t.id === key) || templates[0];
  clearTimeout(poll);
  job = null;
  sid = '';
  template = info.id;
  title = info.name;
  pages = info.pages;
  blank = false;
  search = '';
  filter = 'all';
  reading = false;
  showDesk();
  landing();
  preview(true);
}
function landing() {
  steps(0);
  const info = templates.find((t) => t.id === template) || templates[0];
  $('#controls').innerHTML =
    '<div class="title-row"><h2>答题卡模板</h2>' +
    btn('library', '选择或新建', 'swap', 'link') +
    '</div>' +
    '<div class="tpl">' +
    pdf +
    '<div class="grow"><h3 class="truncate" title="' +
    clean(title) +
    '">' +
    clean(title) +
    '</h3><div class="sub">' +
    info.pages +
    ' 页 <span class="dot">·</span> ' +
    info.count +
    ' 个区域 <span class="dot">·</span> ' +
    { demo: '内置示例', custom: '自定义', precision: '专用模板' }[info.kind] +
    '</div></div>' +
    icon('ok') +
    '</div>' +
    '<div class="line"></div><div class="title-row"><h2 class="flex">导入试卷</h2>' +
    btn('help', '命名规则', 'help', 'link') +
    '</div>' +
    '<div id="drop" class="drop"><img alt="" src="/folder.svg"><h3>将试卷或压缩包拖到这里</h3><div class="sub">支持 RAR、ZIP、JPG 和 PNG</div>' +
    btn('choose', '选择文件', 'upload', 'btn primary') +
    '</div>' +
    (template === 'base'
      ? '<button data-action="demo" class="samplelink"><span class="ico">' +
        icon('sample') +
        '</span><span class="grow">用示例试卷体验<span class="sub">3 份模拟试卷 · 无需准备文件</span></span>' +
        icon('right') +
        '</button>'
      : '<button data-action="library" class="samplelink"><span class="ico">' +
        icon('crop') +
        '</span><span class="grow">模板工坊<span class="sub">查看模板或创建新的位置对应关系</span></span>' +
        icon('right') +
        '</button>');
  let drop = $('#drop');
  drop.onclick = (e) => {
    if (!e.target.closest('button')) $('#files').click();
  };
  drop.ondragover = (e) => {
    e.preventDefault();
    drop.classList.add('hover');
  };
  drop.ondragleave = (e) => {
    if (!drop.contains(e.relatedTarget)) drop.classList.remove('hover');
  };
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.classList.remove('hover');
    upload([...e.dataTransfer.files]).catch(fail);
  };
}
function waitUI(name, note) {
  $('#controls').innerHTML =
    '<div class="loading"><img alt="" src="/folder.svg"><h2>' +
    name +
    '</h2>' +
    progress(null) +
    '<div class="sub">' +
    note +
    '</div></div>';
}
async function upload(files) {
  if (reading || !files.length) return;
  if (files.some((f) => !/\.(png|jpe?g|rar|zip)$/i.test(f.name)))
    throw Error('请选择 RAR、ZIP、JPG 或 PNG 文件');
  if (files.length > 1 && files.some((f) => /\.(zip|rar)$/i.test(f.name)))
    throw Error('请一次选择一个压缩包，或多张扫描件');
  if (files.reduce((n, f) => n + f.size, 0) > 500 * 1024 ** 2)
    throw Error('一次导入请控制在 500 MB 以内');
  const manifest = new TextEncoder().encode(
    JSON.stringify({ template, title, files: files.map((f) => [f.name, f.size]) }),
  );
  const prefix = new ArrayBuffer(4);
  new DataView(prefix).setUint32(0, manifest.length);
  reading = true;
  waitUI('正在读取文件', '文件仅传至本机工作台');
  try {
    openJob(await request('/upload', new Blob([prefix, manifest, ...files])));
  } catch (e) {
    landing();
    throw e;
  } finally {
    reading = false;
  }
}
$('#files').onchange = (e) => {
  const files = [...e.target.files];
  e.target.value = '';
  upload(files).catch(fail);
};
function openJob(d) {
  clearTimeout(poll);
  pages = d.pages;
  tags = d.fields.map((f) => f.tag);
  template = d.template;
  title = d.templateName;
  sid = '';
  search = '';
  filter = 'all';
  showDesk();
  update(d);
}
async function reloadJob(id) {
  const data = await request('/job' + query({ id }));
  if (view === 'home' && id === job?.id) update(data);
}
function update(d) {
  clearTimeout(poll);
  job = d;
  const ids = Object.keys(d.done),
    done = ids.length,
    total = d.ids.length,
    phase = d.phase;
  if (!sid || !d.done[sid]) sid = ids[0] || '';
  const box = $('#controls');
  const err = Object.keys(d.errors);
  const issues = d.issues.length + err.length;
  const totalIssues = issues ? btn('issues', '查看 ' + issues + ' 条异常', 'alert', 'link') : '';
  const header = row(
    '<h2>' +
      ({ failed: '无法生成样卷', sample: '样卷已生成', complete: '生成完成' }[phase] || label[phase]) +
      '</h2>',
    btn('reset', '新建任务', 'plus', 'link'),
  );
  if (phase === 'complete' && d.demo && d.template === 'base' && done) savedExample = { ...d, done };
  const dl = btn('single', '下载单份', 'down', 'btn grow');
  const edit = btn('review', '逐题复核', 'crop', 'btn grow');
  const actions = '<div class="flex">' + edit + dl + '</div>';
  steps(['reading', 'failed', 'sampling'].includes(phase) ? 0 : phase === 'sample' ? 1 : 2);
  if (phase === 'reading' || phase === 'sampling') {
    waitUI(
      phase === 'sampling' ? '正在生成第一份样卷' : '正在配对正反面',
      phase === 'sampling'
        ? '已配对 ' + total + ' 份，正在按题号裁取笔迹'
        : (d.read ? '已读取 ' + d.read + ' 张扫描件' : '正在检查文件名和图片尺寸') +
            '，可在任务记录中查看进度',
    );
  } else if (phase === 'failed') {
    box.innerHTML =
      header +
      '<div class="note fail mt">' +
      clean(d.message) +
      '</div><p class="sub mt">' +
      clean([...d.issues, ...Object.values(d.errors)].slice(0, 3).join(' · ')) +
      '</p><div class="mt">' +
      totalIssues +
      '</div><div class="spacer"></div>' +
      btn('reset', '重新选择文件', 'refresh', 'btn wide primary');
  } else if (phase === 'sample') {
    box.innerHTML =
      header +
      '<div class="slab"><div class="sub truncate">' +
      clean(d.name) +
      '</div><div class="stats">' +
      item('配对成功', total) +
      item('扫描图', d.count) +
      item('异常提示', issues) +
      '</div>' +
      (issues ? '<div class="mt">' + totalIssues + '</div>' : '') +
      '</div>' +
      row('<h3>学号 ' + sid + '</h3>', '<span class="badge good">' + d.pages + ' 页样卷</span>') +
      '<div class="sub mt">' +
      (template === 'precision'
        ? '第 8–14 题放入第 4 页，末格留空。'
        : '请检查 ' + tags.length + ' 个区域的位置、笔迹和空白。') +
      ' 也可以逐题对照扫描原图。</div>' +
      (d.done[sid].length
        ? '<div class="note warn mt">' +
          clean(d.done[sid][0]) +
          '。共 ' +
          d.done[sid].length +
          ' 条提示，可逐题查看。</div>'
        : '<div class="note mt">请确认样卷效果，再生成全部试卷。</div>') +
      '<div class="mt">' +
      actions +
      '</div><div class="spacer"></div>' +
      btn(
        'run',
        total > 1 ? '确认样卷，生成全部 ' + total + ' 份' : '确认样卷并完成',
        'check',
        'btn primary wide',
      );
  } else {
    const flag = ids.filter((k) => priority(d.done[k])).length;
    if (box.dataset.phase !== phase || !$('#search') || box.dataset.job !== job.id) {
      box.innerHTML =
        header +
        '<div class="stack slab" id="progress"></div>' +
        '<div class="flex"><input class="grow" type="search" inputmode="numeric" id="search" aria-label="搜索学号" placeholder="搜索学号" maxlength="16" value="' +
        clean(search) +
        '"><select aria-label="筛选试卷" id="filter"><option value="all">全部</option><option value="urgent">优先复核</option><option value="warn">有提示</option><option value="clear">无待查提示</option></select></div>' +
        '<div class="students" id="students"></div><div id="actions" class="stack"></div>';
      $('#filter').value = filter;
      $('#filter').onchange = (e) => {
        filter = e.target.value;
        drawList();
      };
      $('#search').oninput = (e) => {
        search = e.target.value;
        drawList();
      };
    }
    $('#progress').innerHTML =
      row(
        '<strong>' + done + ' / ' + total + ' 份</strong>',
        '<span class="sub">' +
          (flag ? flag + ' 份优先复核' : '已生成 ' + Math.round((100 * done) / total) + '%') +
          '</span>',
      ) +
      progress((100 * done) / total) +
      (issues
        ? row(
            totalIssues,
            err.length && phase === 'complete' ? btn('run', '重试失败项', 'refresh', 'link') : '',
          )
        : '');
    let main =
      phase === 'complete'
        ? btn('zip', '打包下载 ' + done + ' 份 PDF', 'down', 'btn primary wide', done ? '' : 'disabled')
        : phase === 'paused'
          ? btn('run', '继续生成', 'play', 'btn primary wide')
          : btn(
              'pause',
              phase === 'stopping' ? '正在暂停…' : '暂停生成',
              'pause',
              'btn wide',
              phase === 'stopping' ? 'disabled' : '',
            );
    $('#actions').innerHTML = (done ? actions : '') + main;
    drawList();
  }
  box.dataset.phase = phase;
  box.dataset.job = job.id;
  preview();
  if (['reading', 'sampling', 'running', 'stopping'].includes(phase))
    poll = setTimeout(
      () =>
        reloadJob(d.id).catch((e) => {
          toast('请检查本机服务，稍后将重试');
          if (job?.id === d.id) update(d);
        }),
      1100,
    );
}
function drawList() {
  const list = $('#students');
  if (!list) return;
  const prev = list.scrollTop;
  const visible = job.ids.filter(
    (s) =>
      s.includes(search) &&
      job.done[s] &&
      {
        all: true,
        urgent: priority(job.done[s]),
        warn: job.done[s].length,
        clear: !job.done[s].length,
      }[filter],
  );
  if (visible.length && !visible.includes(sid) && !dialog.open) {
    sid = visible[0];
    preview(true);
  }
  $$('#actions [data-action=single],#actions [data-action=review]').forEach(
    (b) => (b.disabled = !visible.length),
  );
  list.innerHTML =
    visible
      .map((s) => {
        const warnings = job.done[s],
          urgent = priority(warnings);
        return (
          '<button class="student ' +
          (sid === s ? 'selected' : '') +
          '" data-action="student" data-id="' +
          s +
          '">' +
          icon('file') +
          s +
          '<span class="badge ' +
          (urgent ? 'warn' : warnings.length ? '' : 'good') +
          '">' +
          (urgent ? '优先复核' : warnings.length ? warnings.length + ' 条提示' : '无待查提示') +
          '</span>' +
          icon('right') +
          '</button>'
        );
      })
      .join('') || '<div class="empty">暂无匹配的试卷</div>';
  list.scrollTop = prev;
}
function help() {
  modal(
    '使用帮助',
    '<h3>1　选模板或创建自己的模板</h3><p>点击「用示例试卷体验」可直接试用 3 份虚构样卷。在模板工坊选择 1–12 页空白 PDF，再选择参考原卷，框选作答区和对应的输出位置。请使用同方向、同版式的平整扫描件，避免歪斜、透视或裁边变化。</p><p class="flex"><a class="btn" href="/example?file=zip" download>示例扫描件</a><a class="btn" href="/example?file=pdf" download>示例空白 PDF</a></p>' +
      '<h3>2　按学号命名</h3><p>先写 4–16 位数字学号，再注明正反面。同一学生的两张图可以这样命名。</p><p class="note"><code>00000001_00_1_0.PNG</code>　正面<br><code>00000001_00_2_1.PNG</code>　背面</p>' +
      '<p>也支持 <code>00000001_正.png</code> 和 <code>00000001_反.png</code>。一次选多张图片或一个未加密的 RAR、ZIP。每张最多 16 MB，整批最多 1000 张、解压后合计 500 MB。缺面或重复的学号会被跳过。</p>' +
      '<h3>3　先看样卷，再批量导出</h3><p>确认学号和裁剪效果后启动整批生成。可在「逐题复核」中对照原图、重新框选或留空。通用模板按文件名填写学号，框内墨迹与印刷线均会保留，彩色或灰度图转为黑白。请复查靠近边框及空白的项目。</p>' +
      '<h3>文件都保存在这台电脑</h3><p>刷新后可从任务记录继续。删除记录会一并移除工作台中的扫描副本及生成文件，原始文件不受影响。数据保存在用户主目录下的 .moxu 文件夹或自选路径。关闭本机服务后需重新启动才能访问。</p>',
  );
}
async function records() {
  clearTimeout(poll);
  switchNav('records');
  let d = await request('/list');
  if (view !== 'records') return;
  $('#records').innerHTML =
    '<div class="intro"><div><h1>任务记录</h1><p class="description">仅保存在这台电脑上，选择记录可继续处理。</p></div>' +
    btn('reset', '新建任务', 'plus', 'btn primary') +
    '</div><div class="panel">' +
    (d.jobs
      .map(
        (j) =>
          '<div class="record">' +
          icon('file') +
          '<div class="grow"><h3 class="truncate">' +
          clean(j.name) +
          '</h3><div class="sub">' +
          new Date(j.created).toLocaleString('zh-CN', { hour12: false }) +
          ' · ' +
          clean(j.templateName) +
          '</div></div><span class="badge ' +
          (j.phase === 'complete' ? 'good' : '') +
          '">' +
          label[j.phase] +
          '</span><span class="sub">' +
          j.done +
          ' / ' +
          j.total +
          ' 份</span>' +
          btn('open', '打开', '', 'btn', 'data-id="' + j.id + '"') +
          btn(
            'remove',
            '',
            'trash',
            'square',
            'title="删除任务" aria-label="删除任务" data-id="' + j.id + '"',
          ) +
          '</div>',
      )
      .join('') || '<div class="empty">还没有任务。导入第一批试卷后，记录将显示在这里。</div>') +
    '</div>';
  if (d.jobs.some((j) => ['reading', 'sampling', 'running', 'stopping'].includes(j.phase)))
    poll = setTimeout(() => records().catch(fail), 2400);
}
async function review(tag) {
  const seq = ++proofSeq;
  const f = await request('/fields' + query({ id: job.id, sid }));
  if (seq !== proofSeq) return;
  const order = tags
    .filter((t) => f.boxes[t])
    .sort(
      (a, b) =>
        Number(priority([f.warnings[b]])) - Number(priority([f.warnings[a]])) ||
        Number(!!f.warnings[b]) - Number(!!f.warnings[a]),
    );
  tag = tag || order[0];
  const index = order.indexOf(tag),
    edited = f.edits[tag],
    empty = f.empty.includes(tag),
    msg = f.warnings[tag];
  const url = query({ id: job.id, sid, tag, v: job.rev[sid] });
  proof = { tag, order, index, rect: null };
  const options = order
    .map(
      (t) =>
        '<option value="' +
        t +
        '" ' +
        (t === tag ? 'selected' : '') +
        '>' +
        tagName(t) +
        (f.edits[t]
          ? ' · 已调整'
          : f.warnings[t]
            ? ' · 请核对'
            : f.empty.includes(t)
              ? ' · 空白'
              : '') +
        '</option>',
    )
    .join('');
  const reason = edited
    ? edited === 'blank'
      ? '已手动留空'
      : '已使用手工选框'
    : msg || (empty ? '本栏当前为空' : '请对照扫描原图核对笔迹');
  modal(
    '逐题复核 · ' + sid,
    '<div class="row"><select aria-label="题目" id="field">' +
      options +
      '</select><div class="flex">' +
      btn('backTag', '上一项', 'left', 'btn', index ? '' : 'disabled') +
      btn('nextTag', '下一项', 'right', 'btn', index === order.length - 1 ? 'disabled' : '') +
      '</div></div>' +
      '<div class="note mt ' +
      (msg && !edited ? 'warn' : '') +
      '">' +
      clean([f.warnings['学号'], reason].filter(Boolean).join(' · ')) +
      '</div>' +
      '<div class="compare"><div><label>扫描原图 · 拖动重新框选</label><div class="frame"><canvas id="original" aria-label="原始扫描区域，拖动可重新框选"></canvas></div></div><div><label>当前 PDF 裁片 · 第 ' +
      pageOf(tag) +
      ' 页</label><div class="frame">' +
      (empty ? '<span class="sub">此项留空</span>' : '<img alt="当前裁片" src="/snippet' + url + '">') +
      '</div></div></div>' +
      '<div class="sub mt">手工框选会保留框内全部墨迹和印刷线。请避开题号和边框。保存后仅更新这一份 PDF。</div>' +
      '<div class="row mt"><div class="flex">' +
      btn('restore', '恢复自动裁剪', 'refresh', 'btn', edited ? '' : 'disabled') +
      btn('blank', '设为空白', '', 'btn', empty ? 'disabled' : '') +
      '</div><div class="flex">' +
      btn('crop', '保存选框', 'crop', 'btn', 'disabled') +
      btn('confirm', '整份已核对', 'check', 'btn primary') +
      '</div></div>',
    'review',
  );
  $('#field').onchange = (e) => review(e.target.value).catch(fail);
  const c = $('#original'),
    ctx = c.getContext('2d'),
    im = new Image();
  im.onload = () => {
    if (seq !== proofSeq) return;
    c.width = im.width;
    c.height = im.height;
    const b = f.boxes[tag],
      a = f.auto[tag],
      isFill = tag.startsWith('F');
    const dx = Math.max(0, a[1] - (isFill ? 240 : 140)),
      dy = Math.max(0, a[2] - (isFill ? 175 : 110));
    function draw(r) {
      ctx.drawImage(im, 0, 0);
      const [x, y, right, bottom] = r,
        w = right - x,
        h = bottom - y;
      ctx.beginPath();
      ctx.rect(0, 0, c.width, c.height);
      ctx.rect(x, y, w, h);
      ctx.fillStyle = 'rgba(26,72,68,.16)';
      ctx.fill('evenodd');
      ctx.strokeStyle = '#009975';
      ctx.lineWidth = Math.max(2, (c.width / c.getBoundingClientRect().width) * 1.7);
      ctx.strokeRect(x, y, w, h);
    }
    function point(e) {
      let r = c.getBoundingClientRect();
      return [
        Math.max(0, Math.min(c.width, Math.round(((e.clientX - r.left) * c.width) / r.width))),
        Math.max(0, Math.min(c.height, Math.round(((e.clientY - r.top) * c.height) / r.height))),
      ];
    }
    let from = null;
    draw([b[1] - dx, b[2] - dy, b[3] - dx, b[4] - dy]);
    c.onpointerdown = (e) => {
      from = point(e);
      c.setPointerCapture(e.pointerId);
    };
    c.onpointermove = (e) => {
      if (!from) return;
      let [x, y] = from,
        [u, v] = point(e);
      let rect = [Math.min(x, u), Math.min(y, v), Math.max(x, u), Math.max(y, v)];
      proof.rect = Math.abs(x - u) > 2 && Math.abs(y - v) > 2 ? rect : null;
      $('[data-action=crop]').disabled = !proof.rect;
      draw(rect);
    };
    c.onpointerup = c.onpointercancel = () => (from = null);
  };
  im.src = '/original' + url;
}
function download(all) {
  const a = document.createElement('a');
  a.href = '/download' + query({ id: job.id, ...(all ? {} : { sid }) });
  a.download = all ? '墨序-' + Object.keys(job.done).length + '份.zip' : sid + '.pdf';
  document.body.append(a);
  a.click();
  a.remove();
  if (all) toast('正在打包，完成后浏览器会开始下载');
}
async function click(el) {
  const a = el.dataset.action,
    k = el.dataset.id;
  switch (a) {
    case 'close':
      dialog.close();
      break;
    case 'help':
      help();
      break;
    case 'reset':
      reset();
      break;
    case 'home':
      if (!job) {
        reset(template);
        break;
      }
      showDesk();
      if (job) await reloadJob(job.id);
      else {
        landing();
        preview(true);
      }
      break;
    case 'history':
      await records();
      break;
    case 'library':
      await Workshop.library();
      break;
    case 'toggleBlank':
      blank = !blank;
      preview(true);
      break;
    case 'open':
      openJob(await request('/job' + query({ id: k })));
      break;
    case 'remove':
      modal(
        '删除这条任务记录？',
        '<p>工作台内的扫描副本、手工调整和生成结果将一并删除。原始文件和已下载的文件不受影响。</p>' +
          row(
            btn('close', '取消'),
            btn('delete', '删除记录', 'trash', 'btn danger', 'data-id="' + k + '"'),
          ),
      );
      break;
    case 'delete':
      await act('delete', { id: k });
      if (savedExample?.id === k) savedExample = null;
      dialog.close();
      if (job?.id === k) {
        job = null;
        sid = '';
        title = defaultName;
        template = 'base';
        preview(true);
      }
      await records();
      break;
    case 'choose':
      $('#files').click();
      break;
    case 'demo':
      el.disabled = true;
      try {
        openJob(await act('demo'));
      } finally {
        el.disabled = false;
      }
      break;
    case 'student':
      sid = k;
      drawList();
      preview(true);
      if (innerWidth <= 830) $('#viewer').scrollIntoView({ block: 'nearest' });
      break;
    case 'issues':
      modal(
        '导入与生成异常',
        '<p>下列文件可能未包含在导出结果中，请核对。</p>' +
          [...job.issues, ...Object.entries(job.errors).map(([k, v]) => k + ' · ' + v)]
            .map((t) => '<p class="note warn">' + clean(t) + '</p>')
            .join(''),
      );
      break;
    case 'minus':
    case 'plus':
    case 'fit':
      zoom = a === 'fit' ? 1 : Math.max(0.5, Math.min(3, zoom + (a === 'plus' ? 0.25 : -0.25)));
      sizePaper();
      break;
    case 'full': {
      const full = $('#viewer').classList.toggle('full');
      $('#full').innerHTML = icon(full ? 'shrink' : 'expand');
      $('#full').title = full ? '退出全屏' : '全屏预览';
      zoom = 1;
      sizePaper();
      break;
    }
    case 'page':
      showPage(Number(el.dataset.num));
      break;
    case 'prev':
      showPage(page - 1);
      break;
    case 'next':
      showPage(page + 1);
      break;
    case 'pause':
    case 'run':
      el.disabled = true;
      try {
        update(await act(a));
      } finally {
        el.disabled = false;
      }
      break;
    case 'single':
      download(false);
      break;
    case 'zip': {
      const n = Object.values(job.done).filter(priority).length,
        miss = job.issues.length + Object.keys(job.errors).length;
      if (n || miss)
        modal(
          '确认导出',
          '<p>本次打包包含 ' +
            Object.keys(job.done).length +
            ' 份已生成的 PDF。' +
            (miss ? '另有 ' + miss + ' 条导入或生成异常。' : '') +
            (n ? '其中 ' + n + ' 份有优先复核提示，建议先查看。' : '') +
            '</p>' +
            row(btn('close', '返回查看'), btn('download', '继续打包', 'down', 'btn primary')),
        );
      else download(true);
      break;
    }
    case 'download':
      dialog.close();
      download(true);
      break;
    case 'review':
      await review();
      break;
    case 'nextTag':
    case 'backTag':
      await review(proof.order[proof.index + (a === 'nextTag' ? 1 : -1)]);
      break;
    case 'confirm':
      update(await act('confirm'));
      dialog.close();
      drawList();
      toast('当前试卷已标记为核对完成');
      break;
    case 'crop':
    case 'blank':
    case 'restore': {
      const { tag, rect } = proof;
      el.disabled = true;
      try {
        update(await act('edit', { tag, mode: a, rect }));
        showPage(pageOf(tag));
        await review(tag);
      } finally {
        el.disabled = false;
      }
      break;
    }
  }
}
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-action]');
  if (!el || el.disabled) return;
  if (
    view === 'library' &&
    ['home', 'library', 'history', 'reset'].includes(el.dataset.action) &&
    !Workshop.leave()
  )
    return;
  click(el).catch(fail);
});
document.addEventListener('keydown', (e) => {
  if (dialog.open || view !== 'home' || e.target.matches('input,select')) return;
  if (e.key === 'Escape' && $('#viewer').classList.contains('full')) $('#full').click();
  if (e.key === 'ArrowLeft') showPage(page - 1);
  if (e.key === 'ArrowRight') showPage(page + 1);
});
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => e.preventDefault());
dialog.addEventListener('click', (e) => {
  if (e.target === dialog) {
    const r = dialog.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
      dialog.close();
  }
});
async function followLink() {
  if (location.hash === '#example') {
    if (savedExample) openJob(await request('/job' + query({ id: savedExample.id })));
    else openJob(await act('demo'));
  } else if (location.hash === '#history') await records();
  else if (location.hash === '#templates') await Workshop.library();
  if (location.hash) window.history.replaceState(null, '', location.pathname);
}
window.addEventListener('hashchange', () => followLink().catch(fail));
(async function init() {
  const data = await request('/list');
  templates = data.templates;
  defaultName = templates[0].name;
  savedExample = data.jobs.find((j) => j.demo && j.phase === 'complete');
  reset();
  await followLink();
})().catch(() => toast('无法连接本机服务，请重新启动墨序'));
