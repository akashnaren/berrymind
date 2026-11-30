// Nested plain CSS, compressed the same way the Sass build used to emit it.
// Custom properties keep their authored values. Other values are minified.
// A shorter hsl() form replaces an rgb() color; equal length stays rgb().

type Decl = { type: "decl"; prop: string; value: string };
type Rule = { type: "rule"; selector: string; children: AstNode[] };
type AtRule = { type: "atrule"; name: string; prelude: string; children: AstNode[] };
type AstNode = Decl | Rule | AtRule;

type StyleNode = { kind: "style"; selector: string; decls: Decl[] };
type MediaNode = { kind: "media"; prelude: string; children: FlatNode[] };
type KeyframesNode = {
  kind: "keyframes";
  prelude: string;
  frames: { selector: string; decls: Decl[] }[];
};
type FlatNode = StyleNode | MediaNode | KeyframesNode;

function splitTopCommas(input) {
  const parts = [];
  let start = 0;
  let depth = 0;
  let quote = null;
  for (let i = 0; i < input.length; i++) {
    const c = input[i];
    if (quote) {
      if (c === "\\") {
        i += 1;
        continue;
      }
      if (c === quote) quote = null;
      continue;
    }
    if (c === '"' || c === "'") {
      quote = c;
      continue;
    }
    if (c === "(") depth += 1;
    else if (c === ")") depth -= 1;
    else if (c === "," && depth === 0) {
      parts.push(input.slice(start, i));
      start = i + 1;
    }
  }
  parts.push(input.slice(start));
  return parts;
}

function parseList(text, index, endChar) {
  const nodes = [];
  let i = index;
  while (i < text.length) {
    while (i < text.length && /\s/.test(text[i])) i += 1;
    if (i >= text.length) break;
    if (endChar && text[i] === endChar) return { nodes, i };
    const start = i;
    let depth = 0;
    let quote = null;
    let ended = null;
    for (; i < text.length; i++) {
      const c = text[i];
      if (quote) {
        if (c === "\\") {
          i += 1;
          continue;
        }
        if (c === quote) quote = null;
        continue;
      }
      if (c === '"' || c === "'") {
        quote = c;
        continue;
      }
      if (c === "(") depth += 1;
      else if (c === ")") depth -= 1;
      else if (depth === 0 && (c === ";" || c === "{")) {
        ended = c;
        break;
      }
    }
    if (!ended) throw new Error(`unterminated at ${start}: ${text.slice(start, start + 80)}`);
    const prelude = text.slice(start, i).trim();
    if (ended === ";") {
      const colon = topLevelColon(prelude);
      if (colon < 0) throw new Error(`declaration without colon: ${prelude}`);
      nodes.push({
        type: "decl",
        prop: prelude.slice(0, colon).trim(),
        value: prelude.slice(colon + 1).trim(),
      });
      i += 1;
    } else {
      i += 1;
      const inner = parseList(text, i, "}");
      i = inner.i + 1;
      if (prelude.startsWith("@")) {
        const match = /^@([A-Za-z-]+)\s*([\s\S]*)$/.exec(prelude);
        if (!match) throw new Error(`bad at-rule ${prelude}`);
        nodes.push({
          type: "atrule",
          name: match[1].toLowerCase(),
          prelude: match[2].trim(),
          children: inner.nodes,
        });
      } else {
        nodes.push({
          type: "rule",
          selector: prelude.replace(/\s+/g, " ").trim(),
          children: inner.nodes,
        });
      }
    }
  }
  if (endChar) throw new Error(`missing ${endChar}`);
  return { nodes, i };
}

function topLevelColon(prelude) {
  let depth = 0;
  let quote = null;
  for (let i = 0; i < prelude.length; i++) {
    const c = prelude[i];
    if (quote) {
      if (c === "\\") {
        i += 1;
        continue;
      }
      if (c === quote) quote = null;
      continue;
    }
    if (c === '"' || c === "'") {
      quote = c;
      continue;
    }
    if (c === "(") depth += 1;
    else if (c === ")") depth -= 1;
    else if (c === ":" && depth === 0) return i;
  }
  return -1;
}

function combine(parent, child) {
  const parents = splitTopCommas(parent);
  const children = splitTopCommas(child);
  const out = [];
  for (const rawParent of parents) {
    const left = rawParent.trim();
    for (const rawChild of children) {
      const right = rawChild.trim();
      if (right.includes("&")) out.push(right.replaceAll("&", left));
      else out.push(`${left} ${right}`);
    }
  }
  return out.join(", ");
}

function flatten(nodes, bucket) {
  for (const node of nodes) {
    if (node.type === "rule") emitRule(node.selector, node.children, bucket);
    else if (node.type === "atrule") emitAt(node, bucket);
    else throw new Error(`unexpected ${node.type} at root`);
  }
}

function emitRule(selector, children, bucket) {
  const decls = [];
  const nested = [];
  for (const child of children) {
    if (child.type === "decl") decls.push(child);
    else nested.push(child);
  }
  if (decls.length) bucket.push({ kind: "style", selector, decls });
  for (const child of nested) {
    if (child.type === "rule") emitRule(combine(selector, child.selector), child.children, bucket);
    else if (child.type === "atrule") emitAt(child, bucket);
    else throw new Error(`unexpected ${child.type}`);
  }
}

function emitAt(node, bucket) {
  if (node.name === "media") {
    const children = [];
    flatten(node.children, children);
    bucket.push({ kind: "media", prelude: node.prelude, children });
    return;
  }
  if (node.name === "keyframes") {
    const frames = [];
    for (const child of node.children) {
      if (child.type !== "rule") throw new Error(`keyframe ${child.type}`);
      const decls = child.children.filter((item) => item.type === "decl");
      if (decls.length !== child.children.length) throw new Error("nested keyframe rule");
      frames.push({ selector: child.selector, decls });
    }
    bucket.push({ kind: "keyframes", prelude: node.prelude, frames });
    return;
  }
  throw new Error(`unsupported @${node.name}`);
}

function compressSelector(selector) {
  return splitTopCommas(selector)
    .map((part) => {
      let text = part.trim().replace(/\s*([>+~])\s*/g, "$1");
      text = text.replace(/\s+/g, " ");
      text = text.replace(/\[([A-Za-z0-9_-]+)=(["'])([A-Za-z0-9_-]+)\2\]/g, "[$1=$3]");
      return text;
    })
    .join(",");
}

function formatAlpha(alpha) {
  if (alpha === 0) return "0";
  if (alpha === 1) return "1";
  let text = String(alpha);
  if (text.includes("e")) {
    text = alpha.toFixed(6).replace(/0+$/, "").replace(/\.$/, "");
  }
  if (text.startsWith("0.")) text = text.slice(1);
  return text;
}

function rgbToHsl(r, g, b) {
  const red = r / 255;
  const green = g / 255;
  const blue = b / 255;
  const max = Math.max(red, green, blue);
  const min = Math.min(red, green, blue);
  const light = (max + min) / 2;
  let hue = 0;
  let sat = 0;
  if (max !== min) {
    const delta = max - min;
    sat = light > 0.5 ? delta / (2 - max - min) : delta / (max + min);
    if (max === red) hue = (green - blue) / delta + (green < blue ? 6 : 0);
    else if (max === green) hue = (blue - red) / delta + 2;
    else hue = (red - green) / delta + 4;
    hue /= 6;
  }
  return [Math.round(hue * 360) % 360, Math.round(sat * 100), Math.round(light * 100)];
}

function shortestColor(r, g, b, a) {
  const alpha = formatAlpha(a);
  if (a === 0 && r === 0 && g === 0 && b === 0) return "rgba(0,0,0,0)";
  const rgba = a === 1 ? `rgb(${r},${g},${b})` : `rgba(${r},${g},${b},${alpha})`;
  const [h, s, l] = rgbToHsl(r, g, b);
  const hsla = a === 1 ? `hsl(${h},${s}%,${l}%)` : `hsla(${h},${s}%,${l}%,${alpha})`;
  if (hsla.length < rgba.length) return hsla;
  if (a === 1) {
    const hex = `#${[r, g, b].map((n) => n.toString(16).padStart(2, "0")).join("")}`;
    if (hex.length <= rgba.length) return hex;
  }
  return rgba;
}

function readBalanced(text, openIndex) {
  let depth = 0;
  let quote = null;
  for (let i = openIndex; i < text.length; i++) {
    const c = text[i];
    if (quote) {
      if (c === "\\") {
        i += 1;
        continue;
      }
      if (c === quote) quote = null;
      continue;
    }
    if (c === '"' || c === "'") {
      quote = c;
      continue;
    }
    if (c === "(") depth += 1;
    else if (c === ")") {
      depth -= 1;
      if (depth === 0) return { inner: text.slice(openIndex + 1, i), end: i + 1 };
    }
  }
  throw new Error(`unbalanced in ${text.slice(openIndex, openIndex + 40)}`);
}

function compressFunction(name, inner) {
  if (name === "rgb" || name === "rgba" || name === "hsl" || name === "hsla") {
    const args = splitTopCommas(inner).map((part) => part.trim());
    if (name === "rgb" || name === "rgba") {
      const r = Number(args[0]);
      const g = Number(args[1]);
      const b = Number(args[2]);
      const a = args.length > 3 ? Number(args[3]) : 1;
      return shortestColor(r, g, b, a);
    }
    return `${name}(${inner})`;
  }
  if (name === "min" || name === "max" || name === "clamp") {
    const args = splitTopCommas(inner).map((part) => compressValue(part.trim()));
    return `${name}(${args.join(",")})`;
  }
  return `${name}(${inner})`;
}

function compressNumericToken(token) {
  return token.replace(/^(-?)(\d*\.?\d+)(.*)$/s, (_all, sign, num, rest) => {
    if (sign === "" && num.startsWith("0.") && num.length > 2) return `.${num.slice(2)}${rest}`;
    return `${sign}${num}${rest}`;
  });
}

function compressValue(raw) {
  const tokens = [];
  let i = 0;
  while (i < raw.length) {
    const c = raw[i];
    if (c === " " || c === "\n" || c === "\t" || c === "\r") {
      i += 1;
      continue;
    }
    if (c === "," || c === "/") {
      tokens.push(c);
      i += 1;
      continue;
    }
    if (c === '"' || c === "'") {
      const quote = c;
      let j = i + 1;
      while (j < raw.length) {
        if (raw[j] === "\\") {
          j += 2;
          continue;
        }
        if (raw[j] === quote) {
          j += 1;
          break;
        }
        j += 1;
      }
      tokens.push(raw.slice(i, j));
      i = j;
      continue;
    }
    if (c === "#") {
      let j = i + 1;
      while (j < raw.length && /[0-9a-fA-F]/.test(raw[j])) j += 1;
      tokens.push(raw.slice(i, j));
      i = j;
      continue;
    }
    const ident =
      /[A-Za-z_]/.test(c) || (c === "-" && /[A-Za-z_-]/.test(raw[i + 1] || ""));
    if (ident) {
      let j = i + 1;
      while (j < raw.length && /[A-Za-z0-9_-]/.test(raw[j])) j += 1;
      const name = raw.slice(i, j);
      if (raw[j] === "(") {
        const balanced = readBalanced(raw, j);
        tokens.push(compressFunction(name, balanced.inner));
        i = balanced.end;
        continue;
      }
      tokens.push(name === "transparent" ? "rgba(0,0,0,0)" : name);
      i = j;
      continue;
    }
    if (c === "+" || c === "-" || c === "." || /[0-9]/.test(c)) {
      let j = i;
      if (raw[j] === "+" || raw[j] === "-") j += 1;
      const numStart = j;
      while (j < raw.length && /[0-9.]/.test(raw[j])) j += 1;
      if (j === numStart) {
        tokens.push(c);
        i += 1;
        continue;
      }
      while (j < raw.length && /[A-Za-z%]/.test(raw[j])) j += 1;
      tokens.push(compressNumericToken(raw.slice(i, j)));
      i = j;
      continue;
    }
    tokens.push(c);
    i += 1;
  }
  let out = "";
  for (const token of tokens) {
    if (token === "," || token === "/") {
      out += token;
      continue;
    }
    if (out && !out.endsWith(",") && !out.endsWith("/")) out += " ";
    out += token;
  }
  return out;
}

function compressDecls(decls) {
  return decls
    .map((decl) => {
      if (decl.prop.startsWith("--")) return `${decl.prop}: ${decl.value}`;
      return `${decl.prop}:${compressValue(decl.value)}`;
    })
    .join(";");
}

function serialize(nodes) {
  let out = "";
  for (const node of nodes) {
    if (node.kind === "style") {
      out += `${compressSelector(node.selector)}{${compressDecls(node.decls)}}`;
    } else if (node.kind === "media") {
      out += `@media${node.prelude}{${serialize(node.children)}}`;
    } else if (node.kind === "keyframes") {
      let body = "";
      for (const frame of node.frames) {
        body += `${compressSelector(frame.selector)}{${compressDecls(frame.decls)}}`;
      }
      out += `@keyframes ${node.prelude}{${body}}`;
    }
  }
  return out;
}

export function compileNestedCss(source: string): string {
  const parsed = parseList(source, 0, null);
  const flat: FlatNode[] = [];
  flatten(parsed.nodes, flat);
  return serialize(flat);
}
