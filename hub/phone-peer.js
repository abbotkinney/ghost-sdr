// Phone peer lane client: makes this phone a first-class mesh node on a Ghost hub.
// Works in a browser, an Android WebView, and Node 22 (WebSocket + WebCrypto built in).
// Frames go out and come in byte for byte; every frame is tagged with
// HMAC-SHA256(key, receiver_nonce | seq_be64 | frame)[:12]. Key: 32+ bytes the user installs.
const TAG = 12;
const hex = (b) => [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
const unhex = (s) => Uint8Array.from(s.match(/../g).map((h) => parseInt(h, 16)));

export async function connectPhonePeer(url, keyBytes, { node = 0, onFrame = () => {}, onClose = () => {} } = {}) {
  if (!keyBytes || keyBytes.length < 32) throw new Error("phone key must be 32+ bytes");
  const key = await crypto.subtle.importKey("raw", keyBytes, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const tag = async (nonce, seq, frame) => {
    const m = new Uint8Array(16 + 8 + frame.length);
    m.set(nonce, 0); new DataView(m.buffer).setBigUint64(16, BigInt(seq)); m.set(frame, 24);
    return new Uint8Array(await crypto.subtle.sign("HMAC", key, m)).slice(0, TAG);
  };
  const eq = (a, b) => { let d = a.length ^ b.length; for (let i = 0; i < a.length; i++) d |= a[i] ^ b[i]; return d === 0; };
  const myNonce = crypto.getRandomValues(new Uint8Array(16));
  const ws = new WebSocket(url); ws.binaryType = "arraybuffer";
  let hubNonce = null, tx = 0, rx = 0;
  let chain = Promise.resolve();                       // keep frames in order through async HMAC
  const ready = new Promise((resolve, reject) => {
    ws.onerror = () => reject(new Error("phone lane connection failed"));
    ws.onclose = () => { onClose(); reject(new Error("closed")); };
    ws.onmessage = (ev) => {
      if (typeof ev.data === "string") {
        const m = JSON.parse(ev.data);
        if (m.ghost_peer !== 1 || hubNonce) return;
        hubNonce = unhex(m.nonce);
        ws.send(JSON.stringify({ ghost_peer: 1, nonce: hex(myNonce), node }));
        resolve();
        return;
      }
      chain = chain.then(async () => {
        const b = new Uint8Array(ev.data);
        const frame = b.slice(0, -TAG);
        rx += 1;
        if (!eq(b.slice(-TAG), await tag(myNonce, rx, frame))) { ws.close(); return; }
        onFrame(frame);
      });
    };
  });
  await ready;
  return {
    send(frame) {
      chain = chain.then(async () => {
        tx += 1;
        const t = await tag(hubNonce, tx, frame);
        const out = new Uint8Array(frame.length + TAG); out.set(frame); out.set(t, frame.length);
        ws.send(out);
      });
      return chain;
    },
    close: () => ws.close(),
  };
}
