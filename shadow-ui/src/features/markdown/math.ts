import { useEffect, useState } from "react";
import type { Options } from "react-markdown";

type Remark = NonNullable<Options["remarkPlugins"]>;
type Rehype = NonNullable<Options["rehypePlugins"]>;
export interface MathPlugins {
  remark: Remark;
  rehype: Rehype;
}

// Code, and math already in double dollars, are left as they are.
const KEEP = /(```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]*`|\$\$[\s\S]*?\$\$)/g;
const MATH = new RegExp(
  [
    String.raw`\\\[([\s\S]+?)\\\]`,
    String.raw`\\\(([\s\S]+?)\\\)`,
    String.raw`(\\begin\{(equation|align|alignat|gather)(\*?)\}[\s\S]*?\\end\{\4\5\})`,
    // Pandoc's rule, so "$5 and $10" stays text.
    String.raw`(?<![\\$])\$(?![\s$])((?:\\\$|[^$\n])+?)(?<![\s\\])\$(?![\d$])`,
  ].join("|"),
  "g",
);

function toDollars(_: string, display?: string, inline?: string, env?: string, _n?: string, _s?: string, single?: string) {
  const block = display ?? env;
  return block !== undefined ? `\n$$\n${block.trim()}\n$$\n` : `$$${inline ?? single}$$`;
}

/* Every way a model writes math, as the double dollars remark-math reads
   with single-dollar math off. */
export function normalizeMath(text: string): string {
  return text
    .split(KEEP)
    .map((part, i) => (i % 2 ? part : part.replace(MATH, toDollars)))
    .join("");
}

export const hasMath = (normalized: string) => normalized.includes("$$") || /^```math\b/m.test(normalized);

/* The physics and siunitx commands models reach for, which KaTeX lacks. */
const MACROS = {
  "\\abs": "\\left\\lvert #1\\right\\rvert",
  "\\norm": "\\left\\lVert #1\\right\\rVert",
  "\\dv": "\\frac{\\mathrm{d}#1}{\\mathrm{d}#2}",
  "\\pdv": "\\frac{\\partial #1}{\\partial #2}",
  "\\vb": "\\mathbf{#1}",
  "\\vu": "\\hat{\\mathbf{#1}}",
  "\\grad": "\\nabla",
  "\\curl": "\\nabla\\times",
  "\\divergence": "\\nabla\\cdot",
  "\\si": "\\mathrm{#1}",
  "\\SI": "#1\\,\\mathrm{#2}",
};

let loaded: MathPlugins | null = null;
let loading: Promise<MathPlugins> | null = null;

function load(): Promise<MathPlugins> {
  loading ??= Promise.all([
    import("remark-math"),
    import("rehype-katex"),
    import("katex/dist/katex.min.css"),
    // Chemistry and units: \ce{H2O}, \pu{9.8 m/s^2}.
    import("katex/contrib/mhchem"),
    // Copying a formula copies its LaTeX.
    import("katex/contrib/copy-tex"),
  ]).then(([{ default: remarkMath }, { default: rehypeKatex }]) => {
    loaded = {
      remark: [[remarkMath, { singleDollarTextMath: false }]],
      rehype: [[rehypeKatex, { throwOnError: false, strict: false, macros: MACROS }]],
    };
    return loaded;
  });
  return loading;
}

export function useMath(wanted: boolean): MathPlugins | null {
  const [plugins, setPlugins] = useState<MathPlugins | null>(loaded);

  useEffect(() => {
    if (!wanted || plugins) return;
    let live = true;
    load()
      .then((p) => live && setPlugins(p))
      .catch((error) => {
        loading = null;
        console.error("Couldn't load math rendering; formulas stay as text.", error);
      });
    return () => {
      live = false;
    };
  }, [wanted, plugins]);

  return wanted ? plugins : null;
}
