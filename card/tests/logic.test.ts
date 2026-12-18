import { describe, expect, it } from 'vitest';
import { en, localize, uk } from '../src/localize';
import {
  PLATFORM,
  cleanModes,
  computeState,
  currentHumidity,
  dryMinutes,
  findRelated,
  humidityRange,
  normalizeLayout,
  pickEntity,
  tidyConfig,
} from '../src/logic';
import type { HassEntity, HomeAssistant, RegistryEntry } from '../src/types';

const H = 'humidifier.xiaomi_humidifier_p3';
const MODES = ['constant', 'sleep', 'strong', 'clean_sleep', 'clean_strong'];

const entity = (state: string, attributes: Record<string, unknown> = {}, entity_id = H): HassEntity => ({
  entity_id,
  state,
  attributes: { available_modes: MODES, ...attributes },
});

const reg = (entity_id: string, translation_key: string | null, device_id = 'dev1', platform = PLATFORM): RegistryEntry => ({
  entity_id,
  device_id,
  platform,
  translation_key,
});

const registry = (...entries: RegistryEntry[]): Record<string, RegistryEntry> =>
  Object.fromEntries(entries.map((entry) => [entry.entity_id, entry]));

const hassWith = (entities: Record<string, RegistryEntry>, states: HassEntity[] = []): HomeAssistant => ({
  states: Object.fromEntries(states.map((s) => [s.entity_id, s])),
  entities,
  callService: async () => undefined,
});

const P3_REGISTRY = registry(
  reg(H, 'humidifier'),
  reg('binary_sensor.p3_low_water', 'water_low'),
  reg('sensor.p3_filter_life', 'filter_life'),
  reg('sensor.p3_drying', 'fan_dry_time'),
  reg('switch.p3_child_lock', 'child_lock'),
  reg('switch.p3_screen', 'screen'),
  reg('switch.p3_buzzer', 'buzzer'),
  reg('sensor.p3_humidity', null),
);

describe('computeState', () => {
  it('follows the mode while the humidifier is on', () => {
    expect(computeState(entity('on', { mode: 'constant' }), 0)).toBe('constant');
    expect(computeState(entity('on', { mode: 'sleep' }), 0)).toBe('sleep');
    expect(computeState(entity('on', { mode: 'strong' }), 0)).toBe('strong');
  });

  it('shows the clean loop, also while its fan dries the filter', () => {
    expect(computeState(entity('on', { mode: 'clean_sleep' }), 27)).toBe('clean_sleep');
    expect(computeState(entity('on', { mode: 'clean_strong' }), 0)).toBe('clean_strong');
  });

  it('is "fan" when the device is off but still dries the filter', () => {
    expect(computeState(entity('off', { mode: 'strong' }), 12)).toBe('fan');
    expect(computeState(entity('off', { mode: 'strong' }), 0)).toBe('off');
  });

  it('handles an unknown mode and missing entities', () => {
    expect(computeState(entity('on', { mode: 'auto' }), 0)).toBe('on');
    expect(computeState(entity('unavailable'), 5)).toBe('unavailable');
    expect(computeState(entity('unknown'), 0)).toBe('unavailable');
  });
});

describe('findRelated', () => {
  it('finds the entities of the same device by translation key', () => {
    expect(findRelated(hassWith(P3_REGISTRY), H)).toEqual({
      water: 'binary_sensor.p3_low_water',
      filter: 'sensor.p3_filter_life',
      dryTime: 'sensor.p3_drying',
      lock: 'switch.p3_child_lock',
      screen: 'switch.p3_screen',
    });
  });

  it('ignores other devices and other integrations', () => {
    const entities = registry(
      reg(H, 'humidifier'),
      reg('switch.other_p3_screen', 'screen', 'dev2'),
      reg('switch.foreign_screen', 'screen', 'dev1', 'xiaomi_miot'),
    );
    expect(findRelated(hassWith(entities), H)).toEqual({});
  });

  it('returns nothing for a humidifier of another integration or without a registry', () => {
    const foreign = registry(reg(H, 'humidifier', 'dev1', 'xiaomi_miot'), reg('switch.p3_screen', 'screen'));
    expect(findRelated(hassWith(foreign), H)).toEqual({});
    expect(findRelated({ states: {}, callService: async () => undefined }, H)).toEqual({});
    expect(findRelated(undefined, H)).toEqual({});
    expect(findRelated(hassWith(P3_REGISTRY), 'humidifier.missing')).toEqual({});
  });
});

describe('dryMinutes', () => {
  const related = { dryTime: 'sensor.p3_drying' };
  const withState = (state: string) => hassWith(P3_REGISTRY, [entity(state, {}, 'sensor.p3_drying')]);

  it('reads the sensor', () => {
    expect(dryMinutes(withState('27'), related)).toBe(27);
    expect(dryMinutes(withState('0'), related)).toBe(0);
  });

  it('is 0 when the value is not a number or the sensor is missing', () => {
    expect(dryMinutes(withState('unavailable'), related)).toBe(0);
    expect(dryMinutes(withState('27'), {})).toBe(0);
    expect(dryMinutes(undefined, related)).toBe(0);
  });
});

describe('entity helpers', () => {
  it('offers clean buttons only when the entity has clean modes', () => {
    expect(cleanModes(entity('on'))).toEqual(['clean_sleep', 'clean_strong']);
    expect(cleanModes(entity('on', { available_modes: ['normal', 'sleep'] }))).toEqual([]);
    expect(cleanModes(entity('on', { available_modes: undefined }))).toEqual([]);
  });

  it('reads humidity and its range', () => {
    expect(currentHumidity(entity('on', { current_humidity: 41.6 }))).toBe(42);
    expect(currentHumidity(entity('on'))).toBeUndefined();
    expect(currentHumidity(entity('on', { current_humidity: 'x' }))).toBeUndefined();
    expect(humidityRange(entity('on', { min_humidity: 40, max_humidity: 70 }))).toEqual([40, 70]);
    expect(humidityRange(entity('on'))).toEqual([40, 70]);
  });

  it('normalizes the layout', () => {
    expect(normalizeLayout('compact')).toBe('compact');
    expect(normalizeLayout('tank')).toBe('tank');
    expect(normalizeLayout('ring')).toBe('ring');
    expect(normalizeLayout('other')).toBe('ring');
    expect(normalizeLayout(undefined)).toBe('ring');
  });
});

describe('pickEntity', () => {
  it('prefers the humidifier of the integration', () => {
    const entities = registry(reg('humidifier.other', null, 'dev9', 'generic_hygrostat'), reg(H, 'humidifier'));
    expect(pickEntity(hassWith(entities, [entity('on', {}, 'humidifier.other'), entity('on')]))).toBe(H);
  });

  it('falls back to a humidifier with clean modes, then to any humidifier', () => {
    const plain = entity('on', { available_modes: ['normal'] }, 'humidifier.a');
    expect(pickEntity(hassWith({}, [plain, entity('on', {}, 'humidifier.b')]))).toBe('humidifier.b');
    expect(pickEntity(hassWith({}, [plain]))).toBe('humidifier.a');
    expect(pickEntity(hassWith({}))).toBe('');
  });
});

describe('tidyConfig', () => {
  it('drops empty values', () => {
    expect(tidyConfig({ type: 'custom:x', entity: H, name: '', layout: 'tank', filter_warning: null })).toEqual({
      type: 'custom:x',
      entity: H,
      layout: 'tank',
    });
  });
});

describe('localize', () => {
  it('has every key in Ukrainian', () => {
    expect(Object.keys(uk).sort()).toEqual(Object.keys(en).sort());
  });

  it('falls back to English for an unknown language', () => {
    expect(localize('off', 'de')).toBe('Off');
    expect(localize('off', 'uk')).toBe('Вимк.');
    expect(localize('off', 'uk-UA')).toBe('Вимк.');
    expect(localize('off')).toBe('Off');
  });
});
