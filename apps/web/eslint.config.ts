import js from "@eslint/js";
import comments from "@eslint-community/eslint-plugin-eslint-comments/configs";
import react from "@eslint-react/eslint-plugin";
import query from "@tanstack/eslint-plugin-query";
import router from "@tanstack/eslint-plugin-router";
import vitest from "@vitest/eslint-plugin";
import { defineConfig, globalIgnores } from "eslint/config";
import prettier from "eslint-config-prettier";
import { createTypeScriptImportResolver } from "eslint-import-resolver-typescript";
import tailwind from "eslint-plugin-better-tailwindcss";
import importX from "eslint-plugin-import-x";
import jestDom from "eslint-plugin-jest-dom";
import jsxA11y from "eslint-plugin-jsx-a11y-x";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import sonarjs from "eslint-plugin-sonarjs";
import testingLibrary from "eslint-plugin-testing-library";
import unicorn from "eslint-plugin-unicorn";
import globals from "globals";
import tseslint from "typescript-eslint";

const TEST_FILES = ["src/**/*.test.{ts,tsx}", "src/test/**"];
const TOOLING_FILES = ["*.config.ts", "scripts/**"];

const COLOR_LITERAL_PATTERN = String.raw`/#[\da-f]{3,8}\b|\b(?:rgb|hsl|hwb|lab|lch|oklab|oklch)a?\(/i`;
const COLOR_PROPERTY_PATTERN =
  "/^(?:color|bgcolor|background|backgroundColor|borderColor|outlineColor|fill|stroke)$/";
const NAMED_COLOR_PATTERN =
  "/^(?!inherit$|currentColor$|transparent$)[a-zA-Z]+$/";
const COLOR_MESSAGE =
  "Use a theme color (palette key or Tailwind token); only the theme defines colors.";

const COLOR_RESTRICTIONS = [
  {
    selector: `Literal[value=${COLOR_LITERAL_PATTERN}]`,
    message: COLOR_MESSAGE,
  },
  {
    selector: `TemplateElement[value.raw=${COLOR_LITERAL_PATTERN}]`,
    message: COLOR_MESSAGE,
  },
  {
    selector: `Property[key.name=${COLOR_PROPERTY_PATTERN}] > Literal[value=${NAMED_COLOR_PATTERN}]`,
    message: COLOR_MESSAGE,
  },
];
const UI_RESTRICTIONS = [
  {
    selector: "JSXAttribute[name.name='style']",
    message: "Style with MUI props or Tailwind classes, not inline styles.",
  },
  {
    selector: String.raw`Literal[value=/^(?:https?|wss?):\/\//]`,
    message:
      "The UI reaches only its own origin: the control plane API and its runtime forward.",
  },
];
const THROUGH_API = (name: string): { name: string; message: string } => ({
  name,
  message:
    "Network access goes through src/api, so every request uses the shared client.",
});
const NETWORK_GLOBALS = [
  "fetch",
  "WebSocket",
  "EventSource",
  "XMLHttpRequest",
].map((name) => THROUGH_API(name));

const RELATIVE_IMPORTS = {
  group: ["./*", "../*"],
  message: "Import from '@/…' instead of a relative path.",
};
// The AG-UI client sends its own requests.
const CHAT_TRANSPORT = ["@ag-ui/client", "@assistant-ui/react-ag-ui"].map(
  (name) => THROUGH_API(name),
);

export default defineConfig(
  globalIgnores([
    "dist",
    "coverage",
    ".tanstack",
    "src/api/generated",
    "src/routeTree.gen.ts",
  ]),
  {
    linterOptions: {
      reportUnusedDisableDirectives: "error",
      reportUnusedInlineConfigs: "error",
    },
  },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [
      js.configs.recommended,
      tseslint.configs.strictTypeChecked,
      tseslint.configs.stylisticTypeChecked,
      importX.flatConfigs.recommended,
      importX.flatConfigs.typescript,
      sonarjs.configs.recommended,
      unicorn.configs.recommended,
      comments.recommended,
      prettier,
    ],
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    settings: {
      "import-x/resolver-next": [createTypeScriptImportResolver()],
    },
    rules: {
      complexity: ["error", 10],
      "max-depth": ["error", 4],
      "max-params": ["error", 5],
      "max-statements": ["error", 50],

      "no-console": "error",
      "no-alert": "error",
      "no-warning-comments": ["error", { terms: ["xxx", "hack"] }],
      "sonarjs/no-commented-code": "error",
      eqeqeq: ["error", "always"],
      "no-else-return": ["error", { allowElseIf: false }],
      "no-param-reassign": "error",
      "object-shorthand": "error",
      "prefer-template": "error",
      "no-restricted-imports": ["error", { patterns: [RELATIVE_IMPORTS] }],

      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/explicit-module-boundary-types": "error",
      "@typescript-eslint/strict-boolean-expressions": [
        "error",
        { allowString: false, allowNumber: false },
      ],
      "@typescript-eslint/switch-exhaustiveness-check": "error",
      "@typescript-eslint/prefer-readonly": "error",
      "@typescript-eslint/naming-convention": [
        "error",
        { selector: "default", format: ["camelCase"] },
        { selector: "import", format: null },
        { selector: "objectLiteralProperty", format: null },
        { selector: "typeProperty", format: null },
        {
          selector: "variable",
          modifiers: ["const"],
          format: ["camelCase", "PascalCase", "UPPER_CASE"],
        },
        { selector: "function", format: ["camelCase", "PascalCase"] },
        { selector: "typeLike", format: ["PascalCase"] },
        { selector: "enumMember", format: ["PascalCase"] },
      ],

      // Type checking already covers these, and they misfire on plugin default exports.
      "import-x/default": "off",
      "import-x/no-named-as-default": "off",
      "import-x/no-named-as-default-member": "off",
      "import-x/no-default-export": "error",
      "import-x/no-cycle": "error",
      "import-x/no-mutable-exports": "error",
      "import-x/no-extraneous-dependencies": [
        "error",
        { devDependencies: false },
      ],
      "import-x/order": [
        "error",
        {
          groups: [
            "builtin",
            "external",
            "internal",
            ["parent", "sibling", "index"],
          ],
          pathGroups: [{ pattern: "@/**", group: "internal" }],
          "newlines-between": "always",
          alphabetize: { order: "asc", caseInsensitive: true },
        },
      ],
      "import-x/no-restricted-paths": [
        "error",
        {
          zones: [
            {
              target: ["./src/!(routes)/**", "./src/*.{ts,tsx}"],
              from: "./src/routes",
              message: "Only the generated route tree imports route modules.",
            },
          ],
        },
      ],

      "unicorn/filename-case": [
        "error",
        { cases: { camelCase: true, pascalCase: true } },
      ],
      // React and the API use null for "no value"; abbreviations such as props are React idiom.
      "unicorn/no-null": "off",
      "unicorn/prevent-abbreviations": "off",
      // React's ref convention requires the "Ref" suffix, which expanding would violate.
      "unicorn/name-replacements": ["error", { ignore: [/Ref$/u] }],

      "@eslint-community/eslint-comments/require-description": "error",
      "@eslint-community/eslint-comments/no-unlimited-disable": "error",
    },
  },
  {
    files: ["src/**/*.{ts,tsx}"],
    extends: [
      react.configs["strict-type-checked"],
      reactHooks.configs.flat["recommended-latest"],
      reactRefresh.configs.vite,
      jsxA11y.configs.strict,
      query.configs["flat/recommended-strict"],
      router.configs["flat/recommended"],
    ],
    languageOptions: { globals: globals.browser },
    plugins: { "better-tailwindcss": tailwind },
    settings: { "better-tailwindcss": { entryPoint: "src/styles.css" } },
    rules: {
      "react-refresh/only-export-components": [
        "error",
        { allowExportNames: ["Route"] },
      ],
      ...tailwind.configs["correctness-error"].rules,
      "better-tailwindcss/no-restricted-classes": [
        "error",
        {
          restrict: [
            {
              pattern: String.raw`\[`,
              message:
                "Arbitrary values bypass the theme; use a token instead.",
            },
          ],
        },
      ],
      "no-restricted-syntax": [
        "error",
        ...COLOR_RESTRICTIONS,
        ...UI_RESTRICTIONS,
      ],
      "no-restricted-globals": ["error", ...NETWORK_GLOBALS],
      "no-restricted-imports": [
        "error",
        { patterns: [RELATIVE_IMPORTS], paths: CHAT_TRANSPORT },
      ],
    },
  },
  {
    files: ["src/theme.ts"],
    rules: { "no-restricted-syntax": ["error", ...UI_RESTRICTIONS] },
  },
  {
    files: ["src/api/**"],
    rules: {
      "no-restricted-globals": "off",
      "no-restricted-imports": ["error", { patterns: [RELATIVE_IMPORTS] }],
    },
  },
  {
    files: TEST_FILES,
    extends: [
      vitest.configs.recommended,
      testingLibrary.configs["flat/react"],
      jestDom.configs["flat/recommended"],
    ],
    rules: {
      "import-x/no-extraneous-dependencies": [
        "error",
        { devDependencies: true },
      ],
      "vitest/consistent-test-it": ["error", { fn: "it" }],
      "vitest/no-conditional-in-test": "error",
      "vitest/prefer-to-be": "error",
    },
  },
  {
    files: ["src/test/setup.ts"],
    rules: {
      // Testing Library cleans up automatically only when Vitest globals are enabled; they are not.
      "testing-library/no-manual-cleanup": "off",
    },
  },
  {
    // File routes are named after URL segments, such as `projects.$projectId.tsx`.
    files: ["src/routes/**"],
    rules: { "unicorn/filename-case": "off" },
  },
  {
    files: TOOLING_FILES,
    languageOptions: { globals: globals.node },
    rules: {
      "import-x/no-default-export": "off",
      "import-x/no-extraneous-dependencies": [
        "error",
        { devDependencies: true },
      ],
    },
  },
);
