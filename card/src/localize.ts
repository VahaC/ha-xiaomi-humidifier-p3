export const en = {
  card_name: 'Xiaomi Humidifier P3',
  card_description: 'Humidifier card with ring, compact and tank layouts',
  off: 'Off',
  constant: 'Constant',
  sleep: 'Sleep',
  strong: 'Strong',
  on: 'On',
  fan: 'Drying the filter',
  clean_sleep: 'Clean sleep',
  clean_strong: 'Clean strong',
  unavailable: 'Unavailable',
  target: 'Target',
  target_short: 'target',
  humidity_now: 'humidity now',
  min: 'min',
  water_ok: 'Water OK',
  water_low: 'Refill water',
  filter: 'Filter',
  lock: 'Lock',
  screen: 'Screen',
  missing_entity: 'Entity not found',

  ed_entity: 'Humidifier',
  ed_name: 'Name',
  ed_layout: 'Layout',
  ed_layout_ring: 'Ring',
  ed_layout_compact: 'Compact',
  ed_layout_tank: 'Tank',
  ed_filter_warning: 'Filter warning below (%)',
};

export type Key = keyof typeof en;

export const uk: Record<Key, string> = {
  card_name: 'Xiaomi Humidifier P3',
  card_description: 'Картка зволожувача з макетами «кільце», «компактний» і «резервуар»',
  off: 'Вимк.',
  constant: 'Постійна',
  sleep: 'Сон',
  strong: 'Потужний',
  on: 'Увімк.',
  fan: 'Сушіння фільтра',
  clean_sleep: 'Очищення, тихо',
  clean_strong: 'Очищення, потужно',
  unavailable: 'Недоступний',
  target: 'Ціль',
  target_short: 'ціль',
  humidity_now: 'вологість зараз',
  min: 'хв',
  water_ok: 'Вода ок',
  water_low: 'Долийте воду',
  filter: 'Фільтр',
  lock: 'Блок',
  screen: 'Екран',
  missing_entity: 'Сутність не знайдено',

  ed_entity: 'Зволожувач',
  ed_name: 'Назва',
  ed_layout: 'Макет',
  ed_layout_ring: 'Кільце',
  ed_layout_compact: 'Компактний',
  ed_layout_tank: 'Резервуар',
  ed_filter_warning: 'Попереджати про фільтр нижче (%)',
};

const languages: Record<string, Record<Key, string>> = { en, uk };

export function localize(key: Key, language?: string): string {
  const lang = (language ?? 'en').split('-')[0];
  return languages[lang]?.[key] ?? en[key];
}
