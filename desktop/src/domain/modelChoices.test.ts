import { describe, expect, it } from 'vitest';
import { canStartOn, isOffered, modelChoices, startCandidates } from './modelChoices';
import type { Account, Model } from './types';
import { AUTO } from './types';

const FLASH = { id: 'gemini-3.8-flash-low', name: 'Gemini 3.8 Flash (Low)' };
const SONNET = { id: 'claude-sonnet-4-6', name: 'Claude Sonnet 4.6 (Thinking)' };
const GPT = { id: 'gpt-oss-120b-medium', name: 'GPT-OSS 120B (Medium)' };
const NEON = { id: 'gemini-4-neon-high', name: 'Gemini 4 Neon (High)' };
const OTHER = { id: 'mystery-1', name: 'Mystery' };

function account(email: string, available?: Model[], overrides: Partial<Account> = {}): Account {
  return {
    email,
    auth_method: 'consumer',
    has_login: true,
    in_rotation: true,
    quota: { state: 'ok' },
    ...(available === undefined ? {} : { available_models: available }),
    ...overrides,
  };
}

describe('startCandidates', () => {
  const accounts = [account('a'), account('b', undefined, { in_rotation: false }), account('c')];

  it('is the rotation for auto rotation and the one account otherwise', () => {
    expect(startCandidates(accounts, AUTO).map((a) => a.email)).toEqual(['a', 'c']);
    expect(startCandidates(accounts, 'b').map((a) => a.email)).toEqual(['b']);
    expect(startCandidates(accounts, 'gone')).toEqual([]);
  });
});

describe('modelChoices', () => {
  it('groups the models by family, in the order agy lists them', () => {
    const choices = modelChoices([account('a', [GPT, NEON, SONNET, OTHER, FLASH])]);

    expect(choices.known).toBe(1);
    expect(choices.groups).toEqual([
      { label: 'Gemini', options: [{ ...NEON, count: 1 }, { ...FLASH, count: 1 }] },
      { label: 'Claude · GPT', options: [{ ...GPT, count: 1 }, { ...SONNET, count: 1 }] },
      { label: null, options: [{ ...OTHER, count: 1 }] },
    ]);
  });

  it('counts how many of the accounts offer each model, and leaves out the ones not read yet', () => {
    const choices = modelChoices([account('a', [NEON, FLASH]), account('b', [FLASH, SONNET]), account('c')]);

    expect(choices.known).toBe(2);
    const counts = Object.fromEntries(
      choices.groups.flatMap((group) => group.options).map((option) => [option.id, option.count]),
    );
    expect(counts).toEqual({ [NEON.id]: 1, [FLASH.id]: 2, [SONNET.id]: 1 });
  });

  it('has nothing to offer when no account has a list', () => {
    expect(modelChoices([account('a')])).toEqual({ groups: [], known: 0 });
    expect(modelChoices([])).toEqual({ groups: [], known: 0 });
  });
});

describe('isOffered', () => {
  it('finds a model in any group', () => {
    const choices = modelChoices([account('a', [NEON, SONNET])]);
    expect(isOffered(choices, SONNET.id)).toBe(true);
    expect(isOffered(choices, FLASH.id)).toBe(false);
  });
});

describe('canStartOn', () => {
  const standard = account('standard', [FLASH, SONNET]);
  const gemini4 = account('gemini4', [NEON, FLASH]);

  it('only asks the account to run the model when the model cannot change', () => {
    expect(canStartOn(gemini4, SONNET.id, false)).toBe(true);
    expect(canStartOn(gemini4, SONNET.id, true)).toBe(false);
    expect(canStartOn(standard, SONNET.id, true)).toBe(true);
  });

  it('never offers an account that cannot be used at all', () => {
    expect(canStartOn(account('x', [FLASH], { has_login: false }), FLASH.id, true)).toBe(false);
  });
});
