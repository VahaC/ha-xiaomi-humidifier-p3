// Review harness: the card against a small simulation of the integration's entities.
import '../src/xiaomi-humidifier-p3-card';

if (new URLSearchParams(location.search).has('shot')) {
  document.documentElement.classList.add('shot');
}

// Stand-in for Home Assistant's own <ha-card>.
customElements.define('ha-card', class extends HTMLElement {});

type State = { entity_id: string; state: string; attributes: Record<string, unknown> };

const PLATFORM = 'xiaomi_humidifier_p3';
const H = 'humidifier.xiaomi_humidifier_p3';
const WATER = 'binary_sensor.xiaomi_humidifier_p3_low_water';
const FILTER = 'sensor.xiaomi_humidifier_p3_filter_life';
const DRY = 'sensor.xiaomi_humidifier_p3_filter_drying_time_left';
const LOCK = 'switch.xiaomi_humidifier_p3_child_lock';
const SCREEN = 'switch.xiaomi_humidifier_p3_screen';

const ent = (entity_id: string, state: string, attributes: Record<string, unknown> = {}): State => ({
  entity_id,
  state,
  attributes,
});

let states: Record<string, State> = {
  [H]: ent(H, 'on', {
    friendly_name: 'Xiaomi Humidifier P3',
    current_humidity: 35,
    humidity: 60,
    min_humidity: 40,
    max_humidity: 70,
    mode: 'strong',
    available_modes: ['constant', 'sleep', 'strong', 'clean_sleep', 'clean_strong'],
  }),
  [WATER]: ent(WATER, 'off'),
  [FILTER]: ent(FILTER, '11'),
  [DRY]: ent(DRY, '0'),
  [LOCK]: ent(LOCK, 'off'),
  [SCREEN]: ent(SCREEN, 'on'),
};

const keys: Record<string, string> = {
  [H]: 'humidifier',
  [WATER]: 'water_low',
  [FILTER]: 'filter_life',
  [DRY]: 'fan_dry_time',
  [LOCK]: 'child_lock',
  [SCREEN]: 'screen',
};
const entities = Object.fromEntries(
  Object.entries(keys).map(([entity_id, translation_key]) => [
    entity_id,
    { entity_id, device_id: 'p3', platform: PLATFORM, translation_key },
  ]),
);

const set = (id: string, state?: string, attributes: Record<string, unknown> = {}): void => {
  const old = states[id];
  states = { ...states, [id]: { ...old, state: state ?? old.state, attributes: { ...old.attributes, ...attributes } } };
};

/** What the integration does for each service the card calls. */
function handle(service: string, data: Record<string, any>): void {
  const id = data.entity_id as string;
  if (service === 'toggle') {
    set(id, states[id].state === 'on' ? 'off' : 'on');
  } else if (service === 'set_humidity') {
    set(id, undefined, { humidity: data.humidity });
  } else if (service === 'turn_off') {
    const wasClean = String(states[H].attributes.mode).startsWith('clean_');
    // The device keeps its last native mode; the fan dries the filter after humidifying.
    set(H, 'off', wasClean ? { mode: String(states[H].attributes.mode).slice(6) } : {});
    set(DRY, wasClean ? '0' : '30');
  } else if (service === 'set_mode') {
    const clean = String(data.mode).startsWith('clean_');
    set(H, 'on', { mode: data.mode });
    set(DRY, clean ? '30' : '0');
  }
}

let language = 'en';
const log = document.getElementById('log')!;
const cards = [...document.querySelectorAll<any>('xiaomi-humidifier-p3-card')];

const push = (): void => {
  const hass = {
    states,
    entities,
    locale: { language },
    callService: async (domain: string, service: string, data: Record<string, any>) => {
      log.textContent = `${domain}.${service} ${JSON.stringify(data)}\n${log.textContent}`;
      handle(service, data);
      setTimeout(push, 150);
    },
  };
  for (const card of cards) card.hass = hass;
};

const Card = customElements.get('xiaomi-humidifier-p3-card') as any;
const stub = Card.getStubConfig({ states, entities });
for (const card of cards) {
  card.setConfig({ type: 'custom:xiaomi-humidifier-p3-card', ...stub, layout: card.dataset.layout });
}

// README screenshots: ?shot&state=constant|clean|drying|low_water&theme=dark&lang=uk
// (tools/screenshots.py opens these pages).
const params = new URLSearchParams(location.search);
switch (params.get('state')) {
  case 'constant':
    handle('set_mode', { entity_id: H, mode: 'constant' });
    break;
  case 'clean':
    handle('set_mode', { entity_id: H, mode: 'clean_sleep' });
    set(DRY, '27');
    break;
  case 'drying':
    handle('turn_off', { entity_id: H });
    set(DRY, '24');
    break;
  case 'low_water':
    handle('turn_off', { entity_id: H });
    set(DRY, '0');
    set(WATER, 'on');
    break;
}
if (params.get('theme') === 'dark') document.documentElement.classList.add('dark');
if (params.get('lang') === 'uk') language = 'uk';
push();

let saved: State | undefined;
document.querySelector('.toolbar')!.addEventListener('click', (ev) => {
  switch ((ev.target as HTMLElement).dataset?.sim) {
    case 'water':
      set(WATER, states[WATER].state === 'on' ? 'off' : 'on');
      break;
    case 'tick':
      set(DRY, String(Math.max(0, Number(states[DRY].state) - 5)));
      break;
    case 'offline':
      if (saved) {
        states = { ...states, [H]: saved };
        saved = undefined;
      } else {
        saved = states[H];
        set(H, 'unavailable');
      }
      break;
    case 'theme':
      document.documentElement.classList.toggle('dark');
      return;
    case 'lang':
      language = language === 'en' ? 'uk' : 'en';
      break;
    default:
      return;
  }
  push();
});

document.getElementById('hum')!.addEventListener('input', (ev) => {
  set(H, undefined, { current_humidity: Number((ev.target as HTMLInputElement).value) });
  push();
});
