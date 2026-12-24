/* ThreeUI Community의 CRT(Cinematic) 화면을 고쳐 쓴 파일. Copyright (c) 2026 Meng To, MIT License.
   원본: https://github.com/MengTo/threeui  라이선스 전문: threeui-LICENSE.txt
   바꾼 점: 필름 카운트다운만 남기고 문구를 한국어로 바꿨으며, 한 번만 재생하는 함수로 감쌌다. */
"use strict";
window.filmLeader=(()=>{
const N = 'ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace', B = '"Helvetica Neue", "Inter", Helvetica, Arial, sans-serif', P = (l, r = 2) => String(Math.floor(l)).padStart(r, "0"), I = 8,G=[{text:"오늘 밤 한 편",corner:"tl"},{text:"필름 거는 중",corner:"bl"},{text:"1권",corner:"br"}];
function U(l, r, a, f) {
  l.beginPath(), l.moveTo(r - f, a), l.lineTo(r + f, a), l.moveTo(r, a - f), l.lineTo(r, a + f), l.stroke(), l.beginPath(), l.arc(r, a, f * 0.52, 0, Math.PI * 2), l.stroke();
}
const paint = (l, r, a, f) => {
  const e = a * 0.112, i = e, s = a - e, d = s - i, t = r / 2, n = i + d / 2, h = d * 0.325, m = (f % I + I) % I, b = m < 7, C = Math.max(2, 9 - Math.ceil(m || 1e-4)), p = l.createLinearGradient(0, i, 0, s);
  p.addColorStop(0, "#101013"), p.addColorStop(0.55, "#08080a"), p.addColorStop(1, "#0d0d10"), l.setTransform(1, 0, 0, 1, 0, 0), l.fillStyle = p, l.fillRect(0, 0, r, a), l.fillStyle = "rgba(236,236,240,0.20)";
  const M = d / 9, T = f * M * 2.4 % M, R = r * 0.011, o = M * 0.34;
  for (let S = i - M + T; S < s + M; S += M)
    l.fillRect(r * 0.022, S, R, o), l.fillRect(r - r * 0.022 - R, S, R, o);
  l.strokeStyle = "rgba(238,238,244,0.16)", l.lineWidth = Math.max(1, a * 16e-4), l.beginPath(), l.moveTo(t, i), l.lineTo(t, s), l.moveTo(r * 0.06, n), l.lineTo(r * 0.94, n), l.stroke(), l.strokeStyle = "rgba(238,238,244,0.30)";
  for (const S of ["tl", "tr", "bl", "br"]) {
    const u = S.endsWith("l") ? r * 0.085 : r * 0.915, y = S.startsWith("t") ? i + d * 0.16 : s - d * 0.16;
    U(l, u, y, a * 0.024);
  }
  if (b) {
    l.strokeStyle = "rgba(240,240,246,0.42)", l.lineWidth = Math.max(1.4, a * 32e-4), l.beginPath(), l.arc(t, n, h, 0, Math.PI * 2), l.stroke(), l.strokeStyle = "rgba(240,240,246,0.22)", l.beginPath(), l.arc(t, n, h * 0.845, 0, Math.PI * 2), l.stroke();
    const S = m % 1 * Math.PI * 2, u = -Math.PI / 2;
    l.fillStyle = "rgba(244,244,250,0.085)", l.beginPath(), l.moveTo(t, n), l.arc(t, n, h, u, u + S), l.closePath(), l.fill(), l.strokeStyle = "rgba(248,248,252,0.70)", l.lineWidth = Math.max(1.2, a * 26e-4), l.beginPath(), l.moveTo(t, n), l.lineTo(t + Math.cos(u + S) * h, n + Math.sin(u + S) * h), l.stroke(), l.strokeStyle = "rgba(238,238,244,0.34)", l.lineWidth = Math.max(1, a * 2e-3);
    for (let y = 0; y < 12; y += 1) {
      const A = u + y / 12 * Math.PI * 2, W = y % 3 === 0 ? h * 1.055 : h * 1.028;
      l.beginPath(), l.moveTo(t + Math.cos(A) * W, n + Math.sin(A) * W), l.lineTo(t + Math.cos(A) * h * 1.1, n + Math.sin(A) * h * 1.1), l.stroke();
    }
    l.textAlign = "center", l.textBaseline = "middle", l.shadowColor = "rgba(255,255,255,0.55)", l.shadowBlur = a * 0.03, l.fillStyle = "#f6f6fa", l.font = `700 ${(h * 1.28).toFixed(2)}px ${B}`, l.fillText(String(C), t, n + h * 0.02), l.shadowBlur = 0;
  } else {
    const S = Math.max(0, 1 - (m - 7) / 0.1);
    S > 0 && (l.fillStyle = `rgba(250,250,252,${(S * 0.62).toFixed(3)})`, l.fillRect(0, i, r, d)), l.textAlign = "center", l.textBaseline = "middle", l.fillStyle = "rgba(244,244,248,0.92)";
    const u = a * 0.052;
    l.font = `500 ${u.toFixed(2)}px ${N}`;
    const y = "오늘 볼 영화는";
    l.shadowColor = "rgba(255,255,255,0.45)", l.shadowBlur = a * 0.02, l.fillText(y, t, n - u * 0.78), l.shadowBlur = 0, l.font = `400 ${(u * 0.42).toFixed(2)}px ${N}`, l.fillStyle = "rgba(232,232,238,0.60)", l.fillText("", t, n + u * 0.62);
  }
  const g = a * 0.0255;
  l.font = `500 ${g.toFixed(2)}px ${N}`, l.textBaseline = "middle", l.fillStyle = "rgba(226,226,232,0.66)";
  for (const S of G) {
    l.textAlign = S.corner.endsWith("l") ? "left" : "right";
    const u = S.corner.endsWith("l") ? r * 0.055 : r * 0.945;
    l.fillText(S.text, u, S.corner.startsWith("t") ? i + d * 0.055 : s - d * 0.055);
  }
  const E = Math.floor(f * 24);
  l.textAlign = "right", l.fillStyle = "rgba(240,240,246,0.82)", l.fillText(`01:${P(E / 1440 % 60)}:${P(E / 24 % 60)}:${P(E % 24)}`, r * 0.945, i + d * 0.055), l.fillStyle = "#000", l.fillRect(0, 0, r, e), l.fillRect(0, s, r, e + 1);
};
const VS="attribute vec2 aPos;\nvoid main(){ gl_Position = vec4(aPos,0.0,1.0); }",FS="precision highp float;\nuniform sampler2D uTex;\nuniform vec2 uRes;\nuniform float uTime;\nuniform float uMotion;\nuniform vec2 uCurve;\nuniform float uScan;\nuniform float uScanDepth;\nuniform float uTriad;\nuniform float uGrille;\nuniform float uChroma;\nuniform float uBar;\nuniform float uFlicker;\nuniform float uGrain;\nuniform float uNoise;\nuniform float uVignette;\nuniform float uMono;\nuniform float uGain;\nuniform float uHalo;\nuniform vec3 uSheen;\nuniform vec3 uRoom;\n\nfloat hash(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }\n\nvec2 curve(vec2 uv){\n  uv = uv*2.0-1.0;\n  vec2 o = uv.yx*uv.yx;\n  uv += uv * o * uCurve;\n  uv = uv*0.5+0.5;\n  return uv;\n}\n\nvoid main(){\n  vec2 fuv = gl_FragCoord.xy / uRes;\n  vec2 uv = curve(fuv);\n  float t = uTime;\n\n  /* analogue transport faults: per-row jitter, a rolling dropout band, and the\n     head-switching scramble along the bottom edge of the raster */\n  float band = 0.0;\n  if (uNoise > 0.001){\n    float row = floor(uv.y * 190.0);\n    float gate = step(0.905, hash(vec2(row, floor(t*15.0))));\n    uv.x += (hash(vec2(row*1.7, floor(t*15.0)+7.0)) - 0.5) * 0.052 * gate * uNoise;\n    float pos = fract(uv.y * 0.8 - t * 0.17);\n    band = smoothstep(0.075, 0.0, pos);\n    uv.x += band * (hash(vec2(floor(uv.y*260.0), floor(t*26.0))) - 0.5) * 0.030 * uNoise;\n    float head = smoothstep(0.030, 0.0, uv.y);\n    uv.x += head * (hash(vec2(floor(uv.y*520.0), floor(t*22.0))) - 0.32) * 0.075 * uNoise;\n    band = max(band, head);\n  }\n\n  vec2 inb = step(vec2(0.0), uv) * step(uv, vec2(1.0));\n  float inside = inb.x*inb.y;\n  vec2 ed = min(uv, 1.0-uv);\n  inside *= smoothstep(0.0,0.020, min(ed.x,ed.y));\n\n  vec2 dir = uv-0.5;\n  float d2 = dot(dir,dir);\n  vec2 ao = dir * (0.0010 + 0.0075*d2) * uChroma;\n  vec3 col;\n  col.r = texture2D(uTex, uv + ao).r;\n  col.g = texture2D(uTex, uv).g;\n  col.b = texture2D(uTex, uv - ao).b;\n\n  /* phosphor halation: a wide cheap tap ring so bright glyphs bloom into the\n     glass instead of relying on the text canvas alone */\n  if (uHalo > 0.001){\n    float s = 0.0038;\n    vec3 wide = texture2D(uTex, uv + vec2( s, 0.0)).rgb\n              + texture2D(uTex, uv + vec2(-s, 0.0)).rgb\n              + texture2D(uTex, uv + vec2(0.0,  s)).rgb\n              + texture2D(uTex, uv + vec2(0.0, -s)).rgb\n              + texture2D(uTex, uv + vec2( s,  s)*0.72).rgb\n              + texture2D(uTex, uv + vec2(-s, -s)*0.72).rgb;\n    col += wide * (uHalo / 6.0);\n  }\n\n  float sl = sin(uv.y*3.14159265*uScan + t*4.0*uMotion);\n  col *= mix(1.0 - uScanDepth, 1.0, sl*sl);\n\n  float gx = gl_FragCoord.x * (6.2831853/max(uTriad, 1.0));\n  vec3 grille = (1.0-uGrille) + uGrille*cos(gx + vec3(0.0,2.094,4.188));\n  col *= mix(vec3(1.0), grille, step(0.001, uGrille));\n  col *= uGain;\n\n  float bar = fract(uv.y*0.5 - t*0.07*uMotion);\n  bar = smoothstep(0.0,0.05,bar)*smoothstep(0.18,0.05,bar);\n  col += bar*uBar*uMotion;\n\n  float sheen = smoothstep(0.55,0.0, distance(uv, vec2(0.50,0.15)));\n  col += sheen*0.030*uSheen;\n\n  float vig = smoothstep(0.98,0.30, length((uv-0.5)*vec2(1.05,1.0)));\n  col *= mix(1.0-uVignette, 1.0, vig);\n  col *= 1.0 - uFlicker*uMotion*sin(t*8.0);\n\n  if (uNoise > 0.001){\n    float st = hash(fuv*uRes*0.5 + vec2(floor(t*24.0), floor(t*24.0)*1.7));\n    col += (st-0.5)*0.135*uNoise;\n    col += band*0.085*uNoise;\n  }\n  col += (hash(fuv + fract(t*0.37)) - 0.5)*uGrain;\n\n  float luma = dot(col, vec3(0.2126,0.7152,0.0722));\n  col = mix(col, vec3(luma), uMono);\n\n  float spill = smoothstep(0.85,0.18, length(fuv-0.5))*0.05;\n  vec3 room = uRoom + uSheen*spill*0.42;\n  col = mix(room, col, inside);\n  col = max(col, uRoom*0.34);\n  gl_FragColor = vec4(col,1.0);\n}";
const V={uCurve:[.085,.125],uScanDepth:.22,uGrille:.14,uChroma:.7,uBar:.022,uFlicker:.02,uGrain:.055,uNoise:0,uVignette:.74,uMono:1,uGain:1.16,uHalo:.2,uSheen:[1,.86,.62],uRoom:[.03,.014,.036],uMotion:1};
return function(cv,ms){return new Promise((done,fail)=>{
 const g=cv.getContext("webgl",{alpha:false,antialias:false,depth:false});if(!g)return fail(Error("WebGL 없음"));
 const r=cv.getBoundingClientRect(),d=Math.min(devicePixelRatio||1,1.5),w=cv.width=Math.max(320,Math.round(r.width*d)),h=cv.height=Math.max(200,Math.round(r.height*d));
 const t=document.createElement("canvas"),x=t.getContext("2d");t.width=Math.min(w,1280);t.height=Math.round(t.width*h/w);
 const p=g.createProgram();for(const [k,c] of [[g.VERTEX_SHADER,VS],[g.FRAGMENT_SHADER,FS]]){const s=g.createShader(k);g.shaderSource(s,c);g.compileShader(s);g.attachShader(p,s);}g.linkProgram(p);if(!g.getProgramParameter(p,g.LINK_STATUS))return fail(Error("셰이더 오류"));g.useProgram(p);
 g.bindBuffer(g.ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),g.STATIC_DRAW);const l=g.getAttribLocation(p,"aPos");g.enableVertexAttribArray(l);g.vertexAttribPointer(l,2,g.FLOAT,false,0,0);
 g.bindTexture(g.TEXTURE_2D,g.createTexture());for(const k of [g.TEXTURE_WRAP_S,g.TEXTURE_WRAP_T])g.texParameteri(g.TEXTURE_2D,k,g.CLAMP_TO_EDGE);for(const k of [g.TEXTURE_MIN_FILTER,g.TEXTURE_MAG_FILTER])g.texParameteri(g.TEXTURE_2D,k,g.LINEAR);g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,true);
 const u=n=>g.getUniformLocation(p,n);for(const k in V){const v=V[k];Array.isArray(v)?g["uniform"+v.length+"f"](u(k),...v):g.uniform1f(u(k),v);}
 g.uniform2f(u("uRes"),w,h);g.uniform1f(u("uScan"),Math.max(120,Math.min(r.height*.4,900)));g.uniform1f(u("uTriad"),Math.max(2,3.6*d));g.viewport(0,0,w,h);const T=u("uTime"),t0=performance.now();
 (function f(){const k=(performance.now()-t0)/ms;if(k>=1||!cv.isConnected){g.getExtension("WEBGL_lose_context")?.loseContext();return done();}
  const m=4+k*3.35;paint(x,t.width,t.height,m);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,t);g.uniform1f(T,m);g.drawArrays(g.TRIANGLES,0,3);requestAnimationFrame(f);})();
});};
})();
