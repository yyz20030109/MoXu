'use strict';
// A profile records normalized rectangles. Reference scans stay in the browser.
const Workshop = (() => {
  const panel = $('#workshop');
  let edit = null,
    epoch = 0;
  const command = (cmd, name, ico = '', cls = 'btn', key = '') =>
    '<button type="button" class="' +
    cls +
    '" data-edit="' +
    cmd +
    '" data-key="' +
    key +
    '">' +
    (ico ? icon(ico) : '') +
    name +
    '</button>';
  const attr = (v) => clean(String(v ?? ''));
  function discard() {
    if (!edit) return;
    ++epoch;
    edit.images.forEach((url) => {
      if (url?.startsWith('blob:')) URL.revokeObjectURL(url);
    });
    if (edit.draft) act('delete-template', { id: edit.id }).catch(() => {});
    edit = null;
    panel.replaceChildren();
  }
  function leave() {
    if (edit?.dirty && !window.confirm('未保存的框选会丢失。确认离开模板编辑器？')) return false;
    discard();
    return true;
  }
  window.addEventListener('beforeunload', (e) => {
    if (edit?.dirty) {
      e.preventDefault();
      e.returnValue = true;
    }
  });
  async function library() {
    clearTimeout(poll);
    switchNav('library');
    const current = ++epoch;
    const d = await request('/list');
    if (current !== epoch || view !== 'library') return;
    templates = d.templates;
    panel.innerHTML =
      '<div class="intro"><div><h1>模板工坊</h1><p class="description">把原卷上的笔迹与 PDF 中的位置一一对应，保存后可用于同版式的整批试卷。</p></div>' +
      command('new', '新建模板', 'plus', 'btn primary') +
      '</div>' +
      '<div class="collection">' +
      templates
        .map((t) => {
          const isBase = t.kind === 'demo',
            isPrivate = t.kind === 'precision';
          const cover = '/page' + query({ template: t.id, page: 1, width: 1000 });
          return (
            '<article class="panel model"><div class="model-img"><img alt="" src="' +
            cover +
            '" loading="lazy"><span class="badge ' +
            (isBase ? 'good' : '') +
            '">' +
            { demo: '内置示例', custom: '自定义', precision: '本机专用' }[t.kind] +
            '</span></div><div class="model-info">' +
            row(
              '<h2 class="truncate" title="' + attr(t.name) + '">' + attr(t.name) + '</h2>',
              t.kind === 'custom' ? command('remove', '删除', '', 'link danger', t.id) : '',
            ) +
            '<div class="sub">' +
            t.pages +
            ' 页 PDF　·　' +
            t.count +
            ' 个作答区</div><div class="flex mt">' +
            command('apply', '使用模板', 'check', 'btn primary grow', t.id) +
            (isPrivate ? '' : command('clone', '编辑副本', 'crop', 'btn grow', t.id)) +
            '</div></div></article>'
          );
        })
        .join('') +
      '<button class="model new-model" data-edit="new"><span>' +
      icon('plus') +
      '</span><h2>用自己的 PDF 创建</h2><p>选择空白 PDF，再对照扫描件框选</p></button></div>' +
      '<section class="panel starter"><div><h2>第一次配置模板？</h2><p class="sub">点击示例卡片上的「编辑副本」，查看两侧编号相同的对应区域。也可以下载虚构样卷，从头试一次。</p></div><div class="flex"><a class="btn" href="/example?file=pdf" download>' +
      icon('down') +
      '空白 PDF</a><a class="btn" href="/example?file=zip" download>' +
      icon('down') +
      '示例原卷</a></div></section>' +
      '<input hidden id="pdfpick" type="file" accept=".pdf,application/pdf">';
    $('#pdfpick').onchange = (e) => newPDF(e.target.files[0]).catch(fail);
  }
  async function newPDF(file) {
    if (!file) return;
    $('#pdfpick').value = '';
    if (file.size > 12 * 1024 ** 2) throw Error('PDF 不能超过 12 MB');
    const serial = ++epoch;
    const res = await request('/template', file);
    if (serial !== epoch || view !== 'library') {
      await act('delete-template', { id: res.id });
      return;
    }
    begin(
      res.id,
      {
        pages: res.pages,
        name: file.name.replace(/\.pdf$/i, '').slice(0, 64),
        fields: [],
        idBox: null,
      },
      true,
    );
  }
  function begin(id, spec, draft) {
    edit = {
      id,
      draft,
      spec,
      selected: 0,
      left: 0,
      right: 1,
      scale: [1, 1],
      images: id === 'base' ? ['/example?file=front', '/example?file=back'] : [null, null],
      dirty: false,
    };
    if (!draft) spec.name = spec.name.slice(0, 59) + ' · 副本';
    if (!spec.fields.length)
      spec.fields.push({ tag: 'R01', label: '第 1 题', source: null, target: null });
    const pages = Array.from(
      { length: spec.pages },
      (_, i) => '<option value="' + (i + 1) + '">第 ' + (i + 1) + ' 页</option>',
    ).join('');
    const surface = (k, heading, ctrl) =>
      '<article class="panel mapping"><div class="maphead"><h2>' +
      heading +
      '</h2>' +
      ctrl +
      '<button data-edit="size" data-key="' +
      k +
      '" class="square" title="切换放大或适应页面" aria-label="切换' +
      heading +
      '缩放">' +
      icon('expand') +
      '</button></div>' +
      '<div class="maparea" id="frame' +
      k +
      '"><div id="sheet' +
      k +
      '" class="map-sheet"><img draggable="false" alt="' +
      heading +
      '"><div class="overlay"></div></div>' +
      (k === 0
        ? '<button data-edit="image" id="chooseimg" class="stack">' +
          icon('upload') +
          '选择此面的参考扫描件<span class="sub">JPG 或 PNG · 仅用于浏览器内定位</span></button>'
        : '') +
      '</div></article>';
    panel.innerHTML =
      '<div class="maker-intro">' +
      command('back', '返回', 'left', 'link') +
      '<input id="template-title" aria-label="模板名称" maxlength="64" value="' +
      attr(spec.name) +
      '">' +
      '<div class="flex"><input id="import-map" hidden type="file" accept=".json,application/json">' +
      command('import', '导入配置', '', 'link') +
      command('export', '导出配置', '', 'link') +
      command('save', '保存并使用', 'check', 'btn primary') +
      '</div></div>' +
      '<div class="panel maptools"><div class="flex"><select aria-label="选择区域" id="mapping"></select><input id="field-name" aria-label="区域名称" maxlength="40" placeholder="区域名称"></div>' +
      '<div class="flex">' +
      command('add', '新增区域', 'plus') +
      command('student', '学号栏', '', 'btn') +
      command('drop', '移除', 'trash') +
      '</div><span id="mapcount" class="badge good"></span></div>' +
      '<div class="mapgrid">' +
      surface(
        0,
        '原卷作答区',
        '<select aria-label="面次" id="side"><option value="0">正面</option><option value="1">背面</option></select><input hidden id="refpick" type="file" accept=".png,.jpg,.jpeg"><button class="link" data-edit="image">选择图片</button>',
      ) +
      surface(1, 'PDF 填入区', '<select aria-label="页码" id="destpage">' + pages + '</select>') +
      '</div>' +
      '<div class="maptip">' +
      icon('help') +
      '<span id="maphelp"></span></div>';
    $('#template-title').oninput = (e) => {
      edit.spec.name = e.target.value;
      edit.dirty = true;
    };
    $('#field-name').oninput = (e) => {
      current().label = e.target.value;
      edit.dirty = true;
      options();
    };
    $('#mapping').onchange = (e) => select(+e.target.value);
    $('#side').onchange = (e) => {
      edit.left = +e.target.value;
      loadSide(0);
    };
    $('#destpage').onchange = (e) => {
      edit.right = +e.target.value;
      loadSide(1);
    };
    $('#refpick').onchange = (e) => {
      const file = e.target.files[0];
      e.target.value = '';
      if (!file) return;
      if (!/\.(jpg|jpeg|png)$/i.test(file.name) || file.size > 16 * 1024 ** 2) {
        toast('请选用 16 MB 以内的 JPG 或 PNG 图片');
        return;
      }
      const old = edit.images[edit.left];
      if (old?.startsWith('blob:')) URL.revokeObjectURL(old);
      edit.images[edit.left] = URL.createObjectURL(file);
      loadSide(0);
    };
    $('#import-map').onchange = (e) => importMap(e.target.files[0]).catch(fail);
    [0, 1].forEach((k) => wire(k));
    select(0);
    window.scrollTo(0, 0);
  }
  async function importMap(file) {
    if (!file) return;
    $('#import-map').value = '';
    if (file.size > 131072) throw Error('配置文件过大');
    const origin = edit,
      body = await file.text();
    if (origin !== edit) return;
    let obj;
    try {
      obj = JSON.parse(body);
    } catch {
      throw Error('无法解析 JSON 文件');
    }
    const checked = await request('/validate-map', { profile: obj, pages: edit.spec.pages });
    if (origin !== edit || !window.confirm('用导入的区域配置替换当前选框？当前 PDF 不变。')) return;
    edit.spec = checked;
    edit.dirty = true;
    $('#template-title').value = checked.name;
    select(0);
  }
  function current() {
    return edit.spec.fields[edit.selected];
  }
  function complete(f) {
    return f.source && f.target && f.label.trim();
  }
  function options() {
    const { spec, selected } = edit;
    $('#mapping').innerHTML =
      spec.fields
        .map(
          (f, i) =>
            '<option value="' +
            i +
            '">' +
            (i + 1) +
            '　' +
            attr(f.label) +
            (complete(f) ? '' : ' · 未完成') +
            '</option>',
        )
        .join('') + (spec.idBox || selected === -1 ? '<option value="-1">学号栏</option>' : '');
    $('#mapping').value = selected;
    $('#mapcount').textContent =
      '已配对 ' + spec.fields.filter(complete).length + ' / ' + spec.fields.length;
    $('#maphelp').textContent =
      selected === -1
        ? '在右侧框出学号打印位置。学号取自文件名。移除该框即可关闭自动填写。'
        : '在原卷上框选笔迹，再在 PDF 上框选对应位置。拖动选框可移动，拖动右下角可缩放。选框外重新拖动可重画。';
  }
  function select(i) {
    edit.selected = i;
    const field = current();
    const target = i < 0 ? edit.spec.idBox : field.target;
    if (field?.source) edit.left = field.source[0];
    if (target) edit.right = target[0];
    $('#field-name').disabled = i < 0;
    $('#field-name').value = field?.label ?? '学号栏';
    $('#side').value = edit.left;
    $('#destpage').value = edit.right;
    $('#frame0').classList.toggle('inactive', i < 0);
    options();
    loadSide(0);
    loadSide(1);
  }
  function loadSide(k) {
    const sheet = $('#sheet' + k),
      image = sheet.querySelector('img');
    const url = k
      ? '/page' + query({ template: edit.id, page: edit.right, width: 1500 })
      : edit.images[edit.left];
    sheet.hidden = !url;
    if (!k) $('#chooseimg').hidden = !!url;
    if (!url) {
      image.removeAttribute('src');
      return;
    }
    image.onload = () => resize(k);
    image.onerror = () => {
      if (!image.getAttribute('src')) return;
      toast('无法显示页面，请重新选择文件');
    };
    if (image.getAttribute('src') !== url) {
      image.src = url;
      $('#frame' + k).scrollTo(0, 0);
    }
    resize(k);
    paint(k);
  }
  function resize(k) {
    const frame = $('#frame' + k);
    if (!frame) return;
    const sheet = $('#sheet' + k),
      img = sheet.querySelector('img');
    const ratio = img.naturalWidth / img.naturalHeight || 0.707;
    const w = Math.min(frame.clientWidth - 28, (frame.clientHeight - 28) * ratio) * edit.scale[k];
    sheet.style.width = w + 'px';
    sheet.style.height = w / ratio + 'px';
  }
  function selectedBox(k) {
    if (edit.selected < 0) return k ? edit.spec.idBox : null;
    return current()[k ? 'target' : 'source'];
  }
  function paint(k) {
    const sheet = $('#sheet' + k);
    if (!sheet) return;
    const page = k ? edit.right : edit.left;
    function box(area, i) {
      if (!area || area[0] !== page) return '';
      const [, x, y, r, b] = area;
      return (
        '<div class="map-rect ' +
        (edit.selected === i ? 'chosen' : '') +
        '" style="left:' +
        x * 100 +
        '%;top:' +
        y * 100 +
        '%;width:' +
        (r - x) * 100 +
        '%;height:' +
        (b - y) * 100 +
        '%"><b>' +
        (i < 0 ? 'ID' : i + 1) +
        '</b><i></i></div>'
      );
    }
    sheet.querySelector('.overlay').innerHTML =
      edit.spec.fields.map((f, i) => box(k ? f.target : f.source, i)).join('') +
      (k ? box(edit.spec.idBox, -1) : '');
  }
  function wire(k) {
    const sheet = $('#sheet' + k);
    const clamp = (n) => Math.min(1, Math.max(0, n));
    let drag = null;
    const pos = (e) => {
      let r = sheet.getBoundingClientRect();
      return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)];
    };
    sheet.onpointerdown = (e) => {
      if (e.button !== 0 || drag || (!k && edit.selected === -1)) return;
      const [x, y] = pos(e),
        box = selectedBox(k),
        page = k ? edit.right : edit.left;
      const same = box && box[0] === page;
      const resize =
        same &&
        Math.abs(box[3] - x) * sheet.clientWidth < 11 &&
        Math.abs(box[4] - y) * sheet.clientHeight < 11;
      const move = !resize && same && x > box[1] && x < box[3] && y > box[2] && y < box[4];
      drag = { x: resize ? box[1] : x, y: resize ? box[2] : y, box, move, page };
      sheet.setPointerCapture(e.pointerId);
      e.preventDefault();
    };
    sheet.onpointermove = (e) => {
      if (!drag) return;
      const [x, y] = pos(e),
        { x: u, y: v, box, move, page } = drag;
      let rect;
      if (move) {
        const dx = Math.max(-box[1], Math.min(1 - box[3], x - u)),
          dy = Math.max(-box[2], Math.min(1 - box[4], y - v));
        rect = [page, box[1] + dx, box[2] + dy, box[3] + dx, box[4] + dy];
      } else {
        if (Math.abs(x - u) < 0.004 || Math.abs(y - v) < 0.004) return;
        rect = [page, Math.min(x, u), Math.min(y, v), Math.max(x, u), Math.max(y, v)];
      }
      if (edit.selected < 0) edit.spec.idBox = rect;
      else current()[k ? 'target' : 'source'] = rect;
      edit.dirty = true;
      paint(k);
    };
    sheet.onpointerup = sheet.onpointercancel = () => {
      drag = null;
      options();
    };
  }
  async function valid() {
    const i = edit.spec.fields.findIndex((f) => !complete(f));
    if (i !== -1) {
      select(i);
      throw Error('请补齐第 ' + (i + 1) + ' 项的名称与两侧选框');
    }
    return request('/validate-map', { profile: edit.spec, pages: edit.spec.pages });
  }
  async function run(cmd, key) {
    switch (cmd) {
      case 'new':
        $('#pdfpick').click();
        break;
      case 'back':
        if (leave()) await library();
        break;
      case 'apply':
        reset(key);
        break;
      case 'clone': {
        const gen = ++epoch;
        const p = await request('/profile' + query({ template: key }));
        if (gen === epoch && view === 'library') begin(key, p, false);
        break;
      }
      case 'remove':
        if (!window.confirm('确定删除本机这份模板？系统将保留所有已有任务。')) break;
        await act('delete-template', { id: key });
        if (template === key) template = 'base';
        await library();
        break;
      case 'image':
        $('#refpick').click();
        break;
      case 'size':
        edit.scale[+key] = edit.scale[+key] === 1 ? 2 : 1;
        resize(+key);
        break;
      case 'add': {
        const f = edit.spec.fields;
        if (f.length >= 99) throw Error('最多可设置 99 个区域');
        let i = 1;
        const tag = () => 'R' + String(i).padStart(2, '0');
        while (f.some((t) => t.tag === tag())) i++;
        f.push({ tag: tag(), label: '第 ' + i + ' 题', source: null, target: null });
        edit.dirty = true;
        select(f.length - 1);
        $('#field-name').select();
        break;
      }
      case 'drop': {
        const i = edit.selected;
        if (i < 0) edit.spec.idBox = null;
        else if (edit.spec.fields.length === 1) throw Error('请至少保留一个作答区');
        else edit.spec.fields.splice(i, 1);
        edit.dirty = true;
        select(Math.max(0, i - 1));
        break;
      }
      case 'student':
        select(-1);
        break;
      case 'import':
        $('#import-map').click();
        break;
      case 'export': {
        const data = await valid(),
          a = document.createElement('a');
        a.download = 'MoXu-map.json';
        a.href = URL.createObjectURL(
          new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
        );
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        break;
      }
      case 'save': {
        const original = edit,
          profile = await valid();
        if (original !== edit) break;
        const data = await request('/profile', { id: edit.id, profile });
        if (original !== edit) break;
        templates.push(data);
        edit.draft = false;
        discard();
        reset(data.id);
        toast('已保存并选用新模板');
        break;
      }
    }
  }
  panel.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-edit]');
    if (!btn || btn.disabled) return;
    btn.disabled = true;
    try {
      await run(btn.dataset.edit, btn.dataset.key);
    } catch (err) {
      fail(err);
    } finally {
      btn.disabled = false;
    }
  });
  window.addEventListener('resize', () => {
    if (edit) {
      resize(0);
      resize(1);
    }
  });
  return { library, leave };
})();
