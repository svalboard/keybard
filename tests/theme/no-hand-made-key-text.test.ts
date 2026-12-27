import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { describe, expect, it } from 'vitest';

// Keys are drawn with keyView() (src/utils/key-view.ts) and named in words with
// keyLabel() (src/utils/key-text.ts). UI code must not make its own key text by
// keeping one line of a two-line legend or stripping "KC_" from a QMK name: that
// is how Mouse 1 came to read "1" and German keys lost their layout letters.
const ROOTS = ['src/layout', 'src/components', 'src/pages', 'src/features'];

/** Files allowed to split or strip, each with the reason. */
const ALLOWED: Record<string, string> = {
    // It draws the key's label as SVG <text>, one element per line; its name in
    // words (the <title>) comes from keyLabel (SurfaceKey.name).
    'src/features/trainer/OverlaySurface.tsx': 'splits the drawn label into SVG text lines',
};

const PATTERNS: [RegExp, string][] = [
    [/\.split\(\s*(['"])\\n\1\s*\)/, 'splits a key legend into lines'],
    [/\.split\(\s*\/\\n\/\s*\)/, 'splits a key legend into lines'],
    [/replace\(\s*\/\^?KC_\//, 'strips KC_ by hand'],
    [/replace\(\s*(['"])KC_\1/, 'strips KC_ by hand'],
];

function files(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
        const p = join(dir, name);
        if (statSync(p).isDirectory()) return files(p);
        return /\.(ts|tsx)$/.test(name) ? [p] : [];
    });
}

describe('UI code names keys only through keyView / keyLabel', () => {
    it('has no hand-made key text outside the allowlist', () => {
        const root = process.cwd();
        const found: string[] = [];
        for (const dir of ROOTS) for (const f of files(join(root, dir))) {
            const rel = relative(root, f).replace(/\\/g, '/');
            if (ALLOWED[rel]) continue;
            readFileSync(f, 'utf8').split('\n').forEach((line, i) => {
                for (const [re, why] of PATTERNS) if (re.test(line)) found.push(`${rel}:${i + 1} ${why}: ${line.trim()}`);
            });
        }
        expect(found).toEqual([]);
    });

    it('catches the patterns it is meant to catch', () => {
        const hits = (s: string) => PATTERNS.some(([re]) => re.test(s));
        expect(hits(`label.split("\\n").pop()`)).toBe(true);
        expect(hits(`label.split('\\n')`)).toBe(true);
        expect(hits(`k.replace(/^KC_/, "")`)).toBe(true);
        expect(hits(`k.replace("KC_", "")`)).toBe(true);
        expect(hits(`keyLabel(kb, k, layout)`)).toBe(false);
    });
});
