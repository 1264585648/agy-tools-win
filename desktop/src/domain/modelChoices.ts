/**
 * The model choice of the new-session dialog: what the accounts a session may start on can run.
 *
 * [INPUT]
 * - domain/catalog::canRun, listed (POS: 账号模型清单判定)
 * - domain/quota::FAMILY_LABEL, familyOf, rotationPool, selectable (POS: 额度读取与自动选号)
 * - domain/types::Account, AUTO, Family (POS: 领域类型)
 * [OUTPUT]
 * - startCandidates / canStartOn: 候选账号与能否在某账号上开始
 * - modelChoices / isOffered: 分组的模型选项与某模型是否在选项中
 * - ModelOption / ModelGroup / ModelChoices: 选项类型
 * [POS] 新会话候选与模型选项。按所选账号（或自动轮换的参与者）算出新会话的候选账号与模型选项，
 *       并统计每个模型有几个账号提供。
 */

import { canRun, listed } from './catalog';
import { FAMILY_LABEL, familyOf, rotationPool, selectable } from './quota';
import type { Account, Family } from './types';
import { AUTO } from './types';

export interface ModelOption {
  id: string;
  name: string;
  tag?: string;
  /** How many of the accounts considered list this model. */
  count: number;
}

export interface ModelGroup {
  /** The family's name; `null` for models that belong to none, which are listed unlabelled. */
  label: string | null;
  options: ModelOption[];
}

export interface ModelChoices {
  groups: ModelGroup[];
  /** How many of the accounts considered have a model list at all. */
  known: number;
}

const FAMILY_ORDER: readonly (Family | null)[] = ['gemini', 'claude', null];

/** The accounts a session may start on: the one picked, or the rotation for auto rotation. */
export function startCandidates(accounts: readonly Account[], choice: string): readonly Account[] {
  return choice === AUTO ? rotationPool(accounts) : accounts.filter((a) => a.email === choice);
}

/**
 * Whether a session may be pinned to `account`. When `modelFixed` (a conversation being moved
 * on) the account also has to be able to run the model the conversation uses.
 */
export function canStartOn(account: Account, model: string, modelFixed: boolean): boolean {
  return selectable(account) && (!modelFixed || canRun(account, model));
}

/**
 * The models any of `candidates` can run, grouped by family and in the order agy lists them
 * (the first account's list first). A candidate whose list is unknown adds nothing.
 */
export function modelChoices(candidates: readonly Account[]): ModelChoices {
  const found = new Map<string, { name: string; tag?: string; count: number }>();
  let known = 0;
  for (const account of candidates) {
    const models = listed(account);
    if (models === null) continue;
    known += 1;
    for (const { id, name, tag } of models) {
      const entry = found.get(id);
      if (entry) {
        entry.count += 1;
        if (!entry.tag && tag) entry.tag = tag;
      } else {
        found.set(id, { name, tag, count: 1 });
      }
    }
  }
  const byFamily = new Map<Family | null, ModelOption[]>();
  for (const [id, { name, tag, count }] of found) {
    const family = familyOf(id);
    const option: ModelOption = tag ? { id, name, tag, count } : { id, name, count };
    byFamily.set(family, [...(byFamily.get(family) ?? []), option]);
  }
  const groups = FAMILY_ORDER.flatMap((family) => {
    const options = byFamily.get(family);
    return options ? [{ label: family === null ? null : FAMILY_LABEL[family], options }] : [];
  });
  return { groups, known };
}

export function isOffered(choices: ModelChoices, modelId: string): boolean {
  return choices.groups.some((group) => group.options.some((option) => option.id === modelId));
}
