export type Layout = 'ring' | 'compact' | 'tank';

export type CardState =
  | 'unavailable'
  | 'off'
  | 'constant'
  | 'sleep'
  | 'strong'
  | 'on'
  | 'fan'
  | 'clean_sleep'
  | 'clean_strong';

export interface CardConfig {
  type: string;
  /** Humidifier entity of the Xiaomi Humidifier P3 integration (required). */
  entity: string;
  name?: string;
  layout?: Layout;
  /** Filter life (%) below which the chip turns into a warning. */
  filter_warning?: number;
}

export interface HassEntity {
  entity_id: string;
  state: string;
  attributes: Record<string, any>;
}

/** Entry of the entity registry as the frontend exposes it in `hass.entities`. */
export interface RegistryEntry {
  entity_id: string;
  device_id?: string | null;
  platform?: string;
  translation_key?: string | null;
}

export interface HomeAssistant {
  states: Record<string, HassEntity | undefined>;
  entities?: Record<string, RegistryEntry | undefined>;
  locale?: { language: string };
  language?: string;
  callService(domain: string, service: string, data?: Record<string, unknown>): Promise<unknown>;
}

/** Other entities of the same device, found through the entity registry. */
export interface Related {
  water?: string;
  filter?: string;
  dryTime?: string;
  lock?: string;
  screen?: string;
}
