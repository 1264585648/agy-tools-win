import { describe, expect, it } from 'vitest';
import { countGemini4, hasGemini4, isGemini4, modelsOf } from './gemini4';
import type { Account, ModelGroups } from './types';

function account(models?: ModelGroups): Account {
  return {
    email: 'a@gmail.com',
    auth_method: 'consumer',
    has_login: true,
    in_rotation: true,
    quota: models === undefined ? { state: 'unknown' } : { state: 'ok', models },
  };
}

const STANDARD = { gemini: ['Gemini 3.8 Flash'], claude: ['Claude Sonnet 4.6', 'GPT-OSS 120B'] };
const WITH_GEMINI_4 = {
  gemini: ['Gemini 4 Neon', 'Gemini 4 Hydrogen', 'Orchestrator (Neon)', 'Gemini 3.8 Flash'],
  claude: ['Claude Opus 5.5'],
};

describe('isGemini4', () => {
  it('recognises the Gemini 4 series by name, whatever the letter case', () => {
    expect(isGemini4('Gemini 4 Neon')).toBe(true);
    expect(isGemini4('gemini 4 hydrogen')).toBe(true);
    expect(isGemini4('Gemini 4')).toBe(true);
  });

  it('does not take other models for it', () => {
    expect(isGemini4('Gemini 3.8 Flash')).toBe(false);
    expect(isGemini4('Gemini 40 Pro')).toBe(false);
    expect(isGemini4('Orchestrator (Neon)')).toBe(false);
    expect(isGemini4('Claude Opus 5.5')).toBe(false);
  });
});

describe('modelsOf', () => {
  it('lists the models of one family for one account', () => {
    expect(modelsOf(account(STANDARD), 'claude')).toEqual(['Claude Sonnet 4.6', 'GPT-OSS 120B']);
  });

  it('is empty while agy has not said, so nothing is made up', () => {
    expect(modelsOf(account(), 'gemini')).toEqual([]);
    expect(modelsOf(account({ claude: ['Claude Opus 5.5'] }), 'gemini')).toEqual([]);
  });
});

describe('hasGemini4', () => {
  it('is true when agy lists Gemini 4 models for the account', () => {
    expect(hasGemini4(account(WITH_GEMINI_4))).toBe(true);
  });

  it('is false when agy lists Gemini models for it, none of them Gemini 4', () => {
    expect(hasGemini4(account(STANDARD))).toBe(false);
  });

  it('is unknown, not false, while agy has listed no Gemini models for the account', () => {
    expect(hasGemini4(account())).toBeNull();
    expect(hasGemini4(account({ gemini: [] }))).toBeNull();
    expect(hasGemini4(account({ claude: ['Claude Opus 5.5'] }))).toBeNull();
  });
});

describe('countGemini4', () => {
  it('counts only the accounts known to have it', () => {
    const accounts = [account(WITH_GEMINI_4), account(STANDARD), account(), account(WITH_GEMINI_4)];
    expect(countGemini4(accounts)).toBe(2);
    expect(countGemini4([])).toBe(0);
  });
});
