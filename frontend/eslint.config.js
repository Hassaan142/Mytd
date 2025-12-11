const react = require('eslint-plugin-react');
const flowtype = require('eslint-plugin-flowtype');
const jsxa11y = require('eslint-plugin-jsx-a11y');
const prettier = require('eslint-plugin-prettier');
const reactHooks = require('eslint-plugin-react-hooks');
const babelParser = require('@babel/eslint-parser');
const { fixupPluginRules } = require('@eslint/compat');

module.exports = [
  {
    files: ['**/*.js', '**/*.jsx'],
    languageOptions: {
      sourceType: 'module',
      parser: babelParser,
      parserOptions: {
        requireConfigFile: false,
        ecmaFeatures: {
          es6: true,
          jsx: true,
        },
        babelOptions: {
          presets: ['@babel/preset-react', "@babel/preset-flow"],
        },
      },
    },
    plugins: {
      react: react,
      flowtype: flowtype,
      'jsx-a11y': jsxa11y,
      prettier: prettier,
      'react-hooks': fixupPluginRules(reactHooks),
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'no-throw-literal': 'off',
      'prettier/prettier': 'error',
      'jsx-a11y/href-no-hash': 'off',
      'jsx-a11y/anchor-has-content': 'off',
      'jsx-a11y/anchor-is-valid': [
        'warn',
        {
          aspects: ['invalidHref'],
        },
      ],
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'warn',
      'flowtype/space-after-type-colon': 'off',
    },
    ignores: [
      'src/modules/measurements/components/EditPortLinesScreenV2',
      'src/modules/measurements/context/**',
    ],
    settings: {
      react: {
        version: 'detect',
      },
      flowtype: {
        onlyFilesWithFlowAnnotation: true,
      },
    },
  },
];
