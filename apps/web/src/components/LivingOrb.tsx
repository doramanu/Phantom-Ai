"use client";

import { useEffect, useRef, useState } from "react";
import Orb from "@/components/Orb";
import { cn } from "@/lib/utils";

export type Mood = "calm" | "listening" | "thinking" | "speaking";

// How much the surface moves, and how fast.
const MOODS: Record<Mood, [number, number]> = {
  calm: [0.25, 0.45],
  listening: [0.7, 0.8],
  thinking: [0.45, 2.2],
  speaking: [1, 1.3],
};
const TILT = -0.32; // of the orbit, in radians
const ORBIT = { x: 46, y: 13 }; // in percent of the width

const VERTEX = "attribute vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }";
/* A glossy ball of slowly mixing light: a point on the sphere is pushed around by sine waves
   a few times, and where it ends up decides its colour. Stardust floats inside the glass, small
   comets circle around it, and a tap (`tap` seconds ago) makes it wobble and throw sparks. */
const FRAGMENT = `
precision highp float;
uniform float size, time, energy, tap;
uniform vec2 light;
const vec3 WARM = vec3(1., .50, .34), BLUE = vec3(.20, .36, 1.), DEEP = vec3(.03, .03, .22);
const vec3 ROSE = vec3(1., .42, .78), MINT = vec3(.36, .95, .86), GOLD = vec3(1., .84, .52);
vec3 flow(vec3 q, float t) {
  for (int i = 1; i < 6; i++) q += sin(q.zxy * 1.9 + t + float(i) * 1.7) * .46;
  return q;
}
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
mat2 spin(float a) { return mat2(cos(a), -sin(a), sin(a), cos(a)); }
vec3 candy(float x) {
  x = fract(x) * 3.;
  return x < 1. ? mix(GOLD, ROSE, x) : x < 2. ? mix(ROSE, MINT, x - 1.) : mix(MINT, GOLD, x - 2.);
}
// A star with four thin rays. "r" is about its size.
float star(vec2 p, float r) {
  p /= r;
  float l = dot(p, p);
  return exp(-l * 3.) + exp(-l * .5) * .8 * (exp(-abs(p.x) * 7.) + exp(-abs(p.y) * 7.));
}
// Dust in a grid, where every grain has its own place, moment and colour.
vec3 dust(vec2 p, float seed, float pixel) {
  vec2 cell = floor(p);
  float h = hash(cell + seed);
  vec2 at = .25 + .5 * vec2(hash(cell + seed + 3.1), hash(cell + seed + 7.7));
  at += .12 * sin(time * vec2(.7, .5) + h * 40.);
  float blink = pow(.5 + .5 * sin(time * (.8 + h * 1.6) + h * 50.), 3.);
  return candy(h * 7.) * step(.42, h) * blink * star(p - cell - at, max(.05 + .07 * h, pixel));
}
// A comet on a tilted ring: its light, and in w whether it is on our side of the ball.
vec4 comet(vec2 p, float tilt, float wide, float low, float head, vec3 tint) {
  vec2 e = spin(tilt) * p / vec2(wide, wide * low);
  float l = length(e);
  float away = abs(l - 1.) * l / max(length(e / vec2(wide, wide * low)), .001);
  float behind = mod(head - atan(e.y, e.x), 6.2831);
  vec2 now = vec2(cos(head), sin(head)) * vec2(wide, wide * low) * spin(tilt);
  float thin = max(.013 * exp(-behind * .9), 1.2 / size);
  float tail = exp(-away * away / (thin * thin)) * exp(-behind * 1.1) * smoothstep(0., .04, behind);
  float glitter = .55 + .45 * sin(behind * 38. + time * 5.) * sin(behind * 91.);
  float body = star(p - now, max(.03, 4. / size));
  return vec4(tint * tail * mix(1., glitter, smoothstep(.2, 1.4, behind)) * .9 + mix(tint, vec3(1.), .6) * body, step(e.y, 0.));
}
void main() {
  vec2 p = gl_FragCoord.xy * 2. / size - 1.;
  p.y -= .022 * sin(time * 1.9);
  float jelly = exp(-tap * 2.6) * sin(tap * 17.);
  p *= 1. + vec2(-.07, .07) * jelly;
  float angle = atan(p.y, p.x);
  float radius = .56 + .012 * jelly * sin(angle * 4.) + energy * (.018 * sin(angle * 3. + time * 2.) + .012 * sin(angle * 5. - time * 3.));
  float d = length(p) / radius;
  vec3 colour = vec3(0.);
  float alpha = 0.;
  if (d < 1.) {
    float z = sqrt(1. - d * d);
    vec3 n = vec3(p / radius, z);
    vec3 v = n;
    v.xz = spin(time * .16) * v.xz;
    vec3 q = flow(v * 1.15, time * .3);
    vec3 far = flow(v * .75 + vec3(light * .3, 1.), time * .2 + 9.);

    // The colours that swirl inside.
    float a = .5 + .5 * sin(q.x * 1.3 + q.y);
    float b = .5 + .5 * sin(q.z * 1.5 - q.x);
    float c = .5 + .5 * sin(far.y * 1.7 + far.z);
    vec3 inside = mix(DEEP, BLUE, smoothstep(.15, .9, a));
    inside = mix(inside, WARM, smoothstep(.5, 1., b));
    inside = mix(inside, ROSE, smoothstep(.55, 1., 1. - abs(a - b)) * smoothstep(.3, .9, c) * .45);
    // A veil like northern lights, and a heart that glows softly.
    float veil = pow(.5 + .5 * sin(far.x * 2.1 + q.y * .8), 9.);
    inside += MINT * veil * .32 * z;
    inside += mix(ROSE, GOLD, c) * pow(c, 5.) * .32 * z;
    inside += vec3(.75, .6, 1.) * pow(z, 5.) * (.1 + .06 * sin(time * 1.3));
    float lit = max(dot(n, normalize(vec3(light * .7 + vec2(-.3, .5), .8))), 0.);
    colour = mix(DEEP + inside * .28, inside * 1.12, smoothstep(0., .8, lit));

    // Stardust at three depths. The nearer it is, the more it follows the light.
    vec2 g = p / radius;
    float pixel = 1.6 * 5. / (size * .28);
    vec3 grains = dust(spin(time * .05) * (g + light * .04) * 3.2, 1., pixel * .55)
      + dust(spin(-time * .035) * (g + light * .09) * 4.6, 20., pixel * .8) * .8
      + dust(spin(time * .025) * (g + light * .15) * 2.1, 50., pixel * .4);
    colour += grains * smoothstep(.98, .6, d) * (.75 + energy * .5);

    // A liquid skin: it ripples, bends the reflections and shimmers like a soap bubble.
    vec3 m = normalize(n + .05 * sin(q.yzx * 1.8 + time * .5) * z * (1. + energy));
    float grazing = pow(1. - max(n.z, 0.), 2.2);
    vec3 film = .5 + .5 * cos(6.2831 * (vec3(0., .33, .67) + z * 1.3 + q.y * .1 + time * .05));
    colour = mix(colour, film * vec3(1., .85, 1.15), grazing * .7 + .07);

    // What it mirrors: a big window, a thin lamp and a spark.
    vec3 r = vec3(2. * m.z * m.xy, 2. * m.z * m.z - 1.);
    vec2 w = r.xy - vec2(-.60, .66) - light * .35;
    w = mat2(.88, -.47, .47, .88) * w;
    float pane = smoothstep(.40, .16, abs(w.x)) * smoothstep(.25, .08, abs(w.y));
    colour += pane * (.2 + .5 * w.y);
    float lamp = abs(length(r.xy + light * .2) - .93);
    colour += smoothstep(.07, 0., lamp) * smoothstep(.25, .9, dot(normalize(r.xy), vec2(.74, -.67))) * vec3(.75, .82, 1.) * .6;
    colour += pow(max(dot(r, normalize(vec3(vec2(-.42, .78) + light * .4, .62))), 0.), 220.) * .9;
    colour += mix(BLUE, WARM, b) * pow(1. - z, 4.) * .6;
    colour = clamp(colour, 0., 1.);
    alpha = smoothstep(1., .985, d);
  }
  // The light it throws around itself.
  float warm = .5 + .5 * sin(angle + time * .3);
  float edge = max(0., 1. - smoothstep(.56, .98, length(p)));
  float halo = exp(-max(d - 1., 0.) * 5.) * edge * (.36 + energy * .22) * (1. - alpha);
  vec3 shine = mix(mix(BLUE, WARM, warm * .7), ROSE, .35 * (.5 + .5 * sin(angle * 2. - time * .4))) * halo;

  // Comets, in front of the ball and faintly through it.
  vec4 one = comet(p, .42, .80, .30, time * 1.15, GOLD);
  vec4 two = comet(p, -.62, .74, .36, -time * .85 + 2., MINT);
  vec4 three = comet(p, 1.35, .69, .28, time * .7 + 4., ROSE);
  shine += one.rgb * mix(1. - alpha * .88, 1., one.w);
  shine += two.rgb * mix(1. - alpha * .88, 1., two.w);
  shine += three.rgb * mix(1. - alpha * .88, 1., three.w);

  // A few fireflies that rise and blink around it.
  vec2 air = p * 3.4 - vec2(.3 * sin(time * .3), time * .16);
  shine += dust(air, 90., 5. * 1.6 / size) * (1. - alpha) * smoothstep(1., .72, length(p)) * .8;

  // Sparks from a tap.
  if (tap < 1.8) {
    for (int i = -1; i < 2; i++) {
      float slice = mod(floor(angle / 6.2831 * 18.) + float(i), 18.);
      float h = hash(vec2(slice, 5.));
      float to = (slice + .3 + .4 * h) / 18. * 6.2831;
      float far_ = .5 + (.18 + .22 * h) * (1. - exp(-tap * 3.2));
      vec2 at = vec2(cos(to), sin(to)) * far_ - vec2(0., .07 * tap * tap);
      shine += candy(h * 5.) * star(p - at, max(.024 + .024 * h, 4. / size)) * smoothstep(1.8, .3, tap) * smoothstep(0., .08, tap);
    }
  }
  shine *= smoothstep(1., .9, max(abs(p.x), abs(p.y)));
  float glow = min(1., max(shine.r, max(shine.g, shine.b)));
  gl_FragColor = vec4(min(colour * alpha + shine, 1.), max(alpha, glow));
}`;

function program(gl: WebGLRenderingContext) {
  const made = gl.createProgram();
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(made, shader);
  }
  gl.linkProgram(made);
  return gl.getProgramParameter(made, gl.LINK_STATUS) ? made : null;
}

/** Phantom, alive. `releases` circle around it. It rests while nobody can see it, and it
 * stands still for people who asked their computer for less motion. */
export default function LivingOrb({
  mood = "calm",
  releases = [],
  className,
}: {
  mood?: Mood;
  releases?: string[];
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const wanted = useRef<Mood>(mood);
  const [plain, setPlain] = useState(false);

  useEffect(() => {
    wanted.current = mood;
  }, [mood]);

  useEffect(() => {
    const view = canvas.current!;
    const gl = view.getContext("webgl", { alpha: true, antialias: false });
    const made = gl && program(gl);
    if (!gl || !made) {
      const timer = setTimeout(() => setPlain(true), 0);
      return () => clearTimeout(timer);
    }
    gl.useProgram(made);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.bindAttribLocation(made, 0, "a");
    gl.vertexAttribPointer(gl.getAttribLocation(made, "a"), 2, gl.FLOAT, false, 0, 0);
    const at = (name: string) => gl.getUniformLocation(made, name);
    const uniforms = { size: at("size"), time: at("time"), energy: at("energy"), light: at("light"), tap: at("tap") };

    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const labels = Array.from(box.current!.querySelectorAll<HTMLElement>("[data-release]"));
    let [energy, speed] = MOODS[wanted.current];
    let time = 4;
    let mood = wanted.current;
    let tap = 9; // seconds ago
    let last = 0;
    let frame = 0;
    const light = [0, 0];
    const pointer = [0, 0];

    const draw = (now: number) => {
      const step = last ? Math.min((now - last) / 1000, 0.05) : 0;
      last = now;
      const [toEnergy, toSpeed] = MOODS[wanted.current];
      energy += (toEnergy - energy) * Math.min(1, step * 4);
      speed += (toSpeed - speed) * Math.min(1, step * 4);
      time += step * speed;
      tap += step;
      // It is glad to have an answer.
      if (mood !== wanted.current && wanted.current === "speaking") tap = 0;
      mood = wanted.current;
      for (const i of [0, 1]) light[i] += (pointer[i] - light[i]) * Math.min(1, step * 5);
      gl.uniform1f(uniforms.size, view.width);
      gl.uniform1f(uniforms.time, time);
      gl.uniform1f(uniforms.energy, energy);
      gl.uniform1f(uniforms.tap, tap);
      gl.uniform2f(uniforms.light, light[0], light[1]);
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      const width = box.current?.clientWidth ?? 0;
      labels.forEach((label, i) => {
        const a = (i / labels.length) * Math.PI * 2 + time * 0.22;
        const x = Math.cos(a) * ORBIT.x;
        const y = Math.sin(a) * ORBIT.y;
        const right = ((x * Math.cos(TILT) - y * Math.sin(TILT)) * width) / 100;
        const down = ((x * Math.sin(TILT) + y * Math.cos(TILT)) * width) / 100;
        const near = (Math.sin(a) + 1) / 2;
        label.style.transform = `translate(-50%, -50%) translate(${right}px, ${down}px) scale(${0.72 + near * 0.33})`;
        label.style.opacity = String(0.3 + near * 0.7);
        label.style.zIndex = near > 0.5 ? "2" : "0";
      });
      frame = still ? 0 : requestAnimationFrame(draw);
    };
    const run = () => {
      cancelAnimationFrame(frame);
      last = 0;
      frame = requestAnimationFrame(draw);
    };

    const fit = new ResizeObserver(() => {
      const pixels = Math.round(view.clientWidth * Math.min(window.devicePixelRatio, 1.5));
      view.width = view.height = Math.min(pixels, 900);
      gl.viewport(0, 0, view.width, view.height);
      if (still) run();
    });
    fit.observe(view);
    const seen = new IntersectionObserver(([entry]) =>
      entry.isIntersecting ? run() : cancelAnimationFrame(frame)
    );
    seen.observe(view);
    const follow = (e: PointerEvent) => {
      const r = view.getBoundingClientRect();
      const part = (n: number) => Math.max(-1, Math.min(1, n));
      pointer[0] = part((e.clientX - r.left - r.width / 2) / r.width);
      pointer[1] = part(-(e.clientY - r.top - r.height / 2) / r.height);
    };
    window.addEventListener("pointermove", follow);
    const poke = () => {
      if (!still) tap = 0;
    };
    const holder = box.current!;
    holder.addEventListener("pointerdown", poke);
    return () => {
      cancelAnimationFrame(frame);
      fit.disconnect();
      seen.disconnect();
      window.removeEventListener("pointermove", follow);
      holder.removeEventListener("pointerdown", poke);
    };
  }, []);

  const half = (sweep: 0 | 1) => (
    <svg
      viewBox="-50 -50 100 100"
      className={cn("absolute inset-0 size-full overflow-visible", sweep ? "z-0" : "z-[2]")}
    >
      <path
        d={`M ${-ORBIT.x} 0 A ${ORBIT.x} ${ORBIT.y} 0 0 ${sweep} ${ORBIT.x} 0`}
        transform={`rotate(${(TILT * 180) / Math.PI})`}
        fill="none"
        stroke="currentColor"
        strokeWidth="0.15"
        opacity={sweep ? 0.2 : 0.45}
      />
    </svg>
  );
  return (
    <div ref={box} aria-hidden className={cn("relative aspect-square", className)}>
      {releases.length > 0 && half(1)}
      <canvas ref={canvas} className={cn("absolute inset-0 z-[1] size-full", plain && "hidden")} />
      {plain && <Orb className="absolute inset-[22%] z-[1]" />}
      {releases.length > 0 && half(0)}
      {releases.map((release) => (
        <span
          key={release}
          data-release
          className="absolute top-1/2 left-1/2 rounded-full border bg-card/80 px-3 py-1 font-mono text-xs whitespace-nowrap opacity-0 backdrop-blur-sm"
        >
          {release}
        </span>
      ))}
    </div>
  );
}
