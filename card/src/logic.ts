// Pure helpers: no DOM, no Lit. Covered by tests/logic.test.ts.
import type { CardConfig, CardState, HassEntity, HomeAssistant, Layout, Related } from './types';

/** Domain of the integration that owns the entities this card understands. */
export const PLATFORM = 'xiaomi_humidifier_p3';

export const NATIVE_MODES = ['constant', 'sleep', 'strong'] as const;
export const CLEAN_MODES = ['clean_sleep', 'clean_strong'] as const;
export type NativeMode = (typeof NATIVE_MODES)[number];
export type CleanMode = (typeof CLEAN_MODES)[number];

/** Translation key of an entity of the integration -> role on the card. */
const ROLES: Record<string, keyof Related> = {
  water_low: 'water',
  filter_life: 'filter',
  fan_dry_time: 'dryTime',
  child_lock: 'lock',
  screen: 'screen',
};

export const clamp = (value: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, value));

export function normalizeLayout(layout: unknown): Layout {
  return layout === 'compact' || layout === 'tank' ? layout : 'ring';
}

/** Finds the sensors and switches that belong to the same device as the humidifier. */
export function findRelated(hass: HomeAssistant | undefined, entityId: string): Related {
  const entities = hass?.entities;
  const self = entities?.[entityId];
  if (!entities || !self?.device_id || self.platform !== PLATFORM) return {};
  const related: Related = {};
  for (const entry of Object.values(entities)) {
    if (!entry || entry.device_id !== self.device_id || entry.platform !== PLATFORM) continue;
    const role = entry.translation_key ? ROLES[entry.translation_key] : undefined;
    if (role && !related[role]) related[role] = entry.entity_id;
  }
  return related;
}

/** Minutes of filter drying left; 0 when unknown. */
export function dryMinutes(hass: HomeAssistant | undefined, related: Related): number {
  const value = Number(related.dryTime ? hass?.states[related.dryTime]?.state : undefined);
  return Number.isFinite(value) ? Math.round(value) : 0;
}

/**
 * State of the card:
 * - the humidifier is on: its mode (a clean mode means the clean loop runs);
 * - it is off but the fan still dries the filter: `fan`;
 * - otherwise `off`.
 */
export function computeState(entity: HassEntity, minutesLeft: number): CardState {
  if (entity.state === 'unavailable' || entity.state === 'unknown') return 'unavailable';
  if (entity.state !== 'on') return minutesLeft > 0 ? 'fan' : 'off';
  const mode = entity.attributes.mode;
  if ((CLEAN_MODES as readonly string[]).includes(mode)) return mode as CleanMode;
  if ((NATIVE_MODES as readonly string[]).includes(mode)) return mode as NativeMode;
  return 'on';
}

/** Clean modes the entity offers; none for a humidifier of another integration. */
export function cleanModes(entity: HassEntity): CleanMode[] {
  const available: unknown = entity.attributes.available_modes;
  if (!Array.isArray(available)) return [];
  return CLEAN_MODES.filter((mode) => available.includes(mode));
}

export function currentHumidity(entity: HassEntity): number | undefined {
  const raw = entity.attributes.current_humidity;
  const value = Number(raw);
  return raw === undefined || raw === null || Number.isNaN(value) ? undefined : Math.round(value);
}

export function humidityRange(entity: HassEntity): [number, number] {
  return [Number(entity.attributes.min_humidity ?? 40), Number(entity.attributes.max_humidity ?? 70)];
}

/** Picks the humidifier for a new card: one of the integration, else any humidifier. */
export function pickEntity(hass: HomeAssistant | undefined): string {
  const registry = Object.values(hass?.entities ?? {});
  const own = registry.find((entry) => entry?.platform === PLATFORM && entry.entity_id.startsWith('humidifier.'));
  if (own) return own.entity_id;
  const states = Object.values(hass?.states ?? {});
  const byModes = states.find((s) => s?.entity_id.startsWith('humidifier.') && cleanModes(s).length > 0);
  const any = states.find((s) => s?.entity_id.startsWith('humidifier.'));
  return (byModes ?? any)?.entity_id ?? '';
}

/** Drops empty values so the saved YAML stays short. */
export function tidyConfig(values: Record<string, unknown>): CardConfig {
  const config: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== '') config[key] = value;
  }
  return config as unknown as CardConfig;
}
