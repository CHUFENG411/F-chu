/**
 * 网络适配器：所有后端调用只从这里走。
 *
 * 为什么单独一个文件——这是「不制造单向门」里最便宜也最值的一条。
 * H5 用 fetch，抖音小程序用 tt.request（流式还要 enableChunked）。
 * 调用散在十个地方，移植就要改十处；集中在这里，只改这一个文件。
 *
 * 其余的（GSAP、innerHTML）都是渲染层，换渲染层时本来就要重写，
 * 不算单向门，所以现在不动它们——迭代速度优先。
 */

const API = (() => {
  // 小程序里换成 tt.request；H5 保持 fetch
  const isMini = typeof tt !== 'undefined' && tt.request;

  const qs = (o) => Object.entries(o)
    .filter(([, v]) => v !== undefined && v !== null && v !== '')
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`)
    .join('&');

  async function getJSON(path, params = {}) {
    const url = `${path}?${qs(params)}`;
    if (isMini) {
      return new Promise((res, rej) => {
        tt.request({ url, success: r => res(r.data), fail: rej });
      });
    }
    const r = await fetch(url);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  }

  async function post(path, params, responseType = 'json') {
    const body = qs(params);
    if (isMini) {
      return new Promise((res, rej) => {
        tt.request({
          url: path, method: 'POST', data: body,
          ...(responseType === 'blob'
            ? { responseType: 'arraybuffer' }
            : { dataType: 'json' }),
          header: { 'content-type': 'application/x-www-form-urlencoded' },
          success: r => res(r.data), fail: rej,
        });
      });
    }
    const r = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' },
      body,
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return responseType === 'blob' ? r.blob() : r.json();
  }

  /**
   * 流式对话。onEvent({t, v}) 逐条回调。
   * H5：fetch + ReadableStream
   * 小程序：tt.request({ enableChunked: true }) + onChunkReceived
   *        （小程序原生不支持 EventSource，只能用分块传输模拟）
   */
  async function streamChat(params, onEvent) {
    const url = '/api/chat';
    const body = qs(params);

    if (isMini) {
      return new Promise((resolve, reject) => {
        let buf = '';
        const task = tt.request({
          url, method: 'POST', data: body, enableChunked: true,
          header: { 'content-type': 'application/x-www-form-urlencoded' },
          success: () => resolve(), fail: reject,
        });
        task.onChunkReceived((res) => {
          buf += decodeChunk(res.data);
          buf = drain(buf, onEvent);
        });
      });
    }

    const resp = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' },
      body,
    });
    if (!resp.ok || !resp.body) throw new Error('stream unavailable');
    const rd = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await rd.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      buf = drain(buf, onEvent);
    }
  }

  // SSE 分帧：两个换行为一条，未收全的留在缓冲区
  function drain(buf, onEvent) {
    const parts = buf.split('\n\n');
    const tail = parts.pop() || '';
    for (const p of parts) {
      if (!p.startsWith('data: ')) continue;
      try { onEvent(JSON.parse(p.slice(6))); } catch { /* 半包，丢弃 */ }
    }
    return tail;
  }

  function decodeChunk(data) {
    // 小程序 onChunkReceived 给的是 ArrayBuffer
    if (typeof data === 'string') return data;
    return new TextDecoder().decode(new Uint8Array(data));
  }

  /**
   * 解读段落：服务端返回的是**结构化片段**而不是 HTML，
   * 因为小程序没有 innerHTML。各端自己决定怎么渲染。
   */
  function segsToHTML(segs) {
    return (segs || []).map(({ p }) =>
      p.map(r => r.em ? `<em>${esc(r.t)}</em>` : esc(r.t)).join('')
    ).join('<br><br>');
  }

  const esc = (s) => String(s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

  return {
    isMini,
    chart:  (p) => post('/api/chart', p),
    cities: () => getJSON('/api/cities'),
    usage:  () => getJSON('/api/usage'),
    chartPng: (p) => post('/api/chart.png', p, 'blob'),
    streamChat,
    segsToHTML,
  };
})();

if (typeof module !== 'undefined') module.exports = API;
