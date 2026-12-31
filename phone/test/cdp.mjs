// node cdp.mjs 'js expression' : run code inside the app on a connected phone (test build)
const l = await (await fetch("http://localhost:9222/json")).json(), ws = new WebSocket(l[0].webSocketDebuggerUrl); let id = 0; const w = new Map();
const send = (method, params = {}) => new Promise(r => { w.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) w.get(m.id)?.(m); else if (/console|exception|crash/i.test(m.method)) console.log(m.method, JSON.stringify(m.params).slice(0, 400)); };
await new Promise(r => ws.onopen = r); setTimeout(() => { console.log("timeout"); process.exit(2); }, +(process.env.T || 50) * 1000);
if (process.env.LOG) { await send("Inspector.enable"); await send("Runtime.enable"); }
const r = await send("Runtime.evaluate", { expression: process.argv[2], awaitPromise: true, returnByValue: true }); console.log(JSON.stringify(r.result?.exceptionDetails || r.result?.result?.value || r.result)); if (process.env.LOG) await new Promise(r => setTimeout(r, +process.env.LOG * 1000)); process.exit(0);
