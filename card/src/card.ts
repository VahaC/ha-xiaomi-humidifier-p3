import {
  mdiAirFilter,
  mdiAirHumidifier,
  mdiLightbulbOn,
  mdiLightbulbOutline,
  mdiLock,
  mdiLockOpenVariant,
  mdiPower,
  mdiShimmer,
  mdiWater,
  mdiWaterAlert,
  mdiWaterPercent,
  mdiWeatherNight,
  mdiWeatherWindy,
} from '@mdi/js';
import { LitElement, type PropertyValues, type TemplateResult, html, nothing, svg } from 'lit';
import { property, state } from 'lit/decorators.js';
import { type Key, localize } from './localize';
import {
  type CleanMode,
  type NativeMode,
  clamp,
  cleanModes,
  computeState,
  currentHumidity,
  dryMinutes,
  findRelated,
  humidityRange,
  normalizeLayout,
} from './logic';
import { cardStyles } from './styles';
import type { CardConfig, CardState, HassEntity, HomeAssistant, Layout, Related } from './types';

const RING_R = 80;
const RING_C = 2 * Math.PI * RING_R;
const RING_ARC = RING_C * 0.75;
const RING_START = 135;
const RING_SWEEP = 270;

const icon = (path: string): TemplateResult =>
  html`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">
    <path d=${path}></path>
  </svg>`;

export class XiaomiHumidifierP3Card extends LitElement {
  static styles = cardStyles;

  @property({ attribute: false }) hass?: HomeAssistant;
  @state() private _config?: CardConfig;
  /** Target chosen in the UI that the device has not confirmed yet. */
  @state() private _pendingTarget?: number;
  @state() private _dragging = false;

  private _pendingTimer?: number;

  setConfig(config: CardConfig): void {
    if (!config?.entity) {
      throw new Error('Select a humidifier entity');
    }
    this._config = config;
  }

  getCardSize(): number {
    return this._layout === 'compact' ? 4 : 6;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    window.clearTimeout(this._pendingTimer);
  }

  protected shouldUpdate(changed: PropertyValues): boolean {
    if (changed.size > 1 || !changed.has('hass')) return true;
    const old = changed.get('hass') as HomeAssistant | undefined;
    if (!old || !this.hass || !this._config) return true;
    if (old.locale?.language !== this.hass.locale?.language) return true;
    if (old.entities !== this.hass.entities) return true;
    const ids = [this._config.entity, ...Object.values(this._related)];
    return ids.some((id) => old.states[id] !== this.hass!.states[id]);
  }

  protected willUpdate(changed: PropertyValues): void {
    if (changed.has('hass') && this._pendingTarget !== undefined && !this._dragging) {
      const old = changed.get('hass') as HomeAssistant | undefined;
      const id = this._config?.entity ?? '';
      const before = old?.states[id]?.attributes.humidity;
      const now = this.hass?.states[id]?.attributes.humidity;
      if (before !== now) this._pendingTarget = undefined;
    }
  }

  // ---------------------------------------------------------------- state

  private get _layout(): Layout {
    return normalizeLayout(this._config?.layout);
  }

  /** Sensors and switches of the same device, found through the entity registry. */
  private get _related(): Related {
    return findRelated(this.hass, this._config?.entity ?? '');
  }

  private _t(key: Key): string {
    return localize(key, this.hass?.locale?.language ?? this.hass?.language);
  }

  private _entity(id?: string): HassEntity | undefined {
    return id ? this.hass?.states[id] : undefined;
  }

  private _target(entity: HassEntity): number {
    const [min, max] = humidityRange(entity);
    const value = this._pendingTarget ?? Number(entity.attributes.humidity ?? min);
    return clamp(Math.round(value), min, max);
  }

  private _statusText(cardState: CardState, entity: HassEntity, left: number): string {
    switch (cardState) {
      case 'clean_sleep':
      case 'clean_strong':
      case 'fan':
        return left > 0 ? `${this._t(cardState)} · ${left} ${this._t('min')}` : this._t(cardState);
      case 'constant':
        return `${this._t('constant')} · ${this._t('target_short')} ${this._target(entity)}%`;
      case 'on':
        return String(entity.attributes.mode ?? this._t('on'));
      default:
        return this._t(cardState);
    }
  }

  // -------------------------------------------------------------- actions

  private _haptic(): void {
    this.dispatchEvent(new CustomEvent('haptic', { detail: 'light', bubbles: true, composed: true }));
  }

  private _moreInfo(): void {
    this.dispatchEvent(
      new CustomEvent('hass-more-info', {
        detail: { entityId: this._config!.entity },
        bubbles: true,
        composed: true,
      }),
    );
  }

  /** Home Assistant shows a failed call as a toast itself, so the rejection is dropped here. */
  private _call(domain: string, service: string, data: Record<string, unknown>): void {
    this.hass!.callService(domain, service, data).catch(() => undefined);
  }

  private _turnOff(): void {
    this._haptic();
    this._call('humidifier', 'turn_off', { entity_id: this._config!.entity });
  }

  /** A native mode also switches the device on; a clean mode starts the clean loop. */
  private _setMode(mode: NativeMode | CleanMode): void {
    this._haptic();
    this._call('humidifier', 'set_mode', { entity_id: this._config!.entity, mode });
  }

  private _toggle(entityId: string): void {
    this._haptic();
    this._call('homeassistant', 'toggle', { entity_id: entityId });
  }

  private _commitTarget(value: number): void {
    this._pendingTarget = value;
    this._call('humidifier', 'set_humidity', { entity_id: this._config!.entity, humidity: value });
    // Fall back to the device value if it never confirms the change.
    window.clearTimeout(this._pendingTimer);
    this._pendingTimer = window.setTimeout(() => {
      this._pendingTarget = undefined;
    }, 8000);
  }

  private _sliderInput(ev: Event): void {
    this._pendingTarget = Number((ev.target as HTMLInputElement).value);
  }

  private _sliderChange(ev: Event): void {
    this._commitTarget(Number((ev.target as HTMLInputElement).value));
  }

  private _ringValue(ev: PointerEvent, min: number, max: number): number {
    const ring = this.renderRoot.querySelector('.ring') as SVGSVGElement;
    const rect = ring.getBoundingClientRect();
    const scale = rect.width / 200;
    const x = ev.clientX - (rect.left + 100 * scale);
    const y = ev.clientY - (rect.top + 100 * scale);
    let rel = ((Math.atan2(y, x) * 180) / Math.PI - RING_START + 360) % 360;
    if (rel > RING_SWEEP) rel = rel > RING_SWEEP + 45 ? 0 : RING_SWEEP;
    return clamp(Math.round((rel / RING_SWEEP) * 100), min, max);
  }

  private _dragStart(ev: PointerEvent): void {
    ev.preventDefault();
    (ev.currentTarget as Element).setPointerCapture(ev.pointerId);
    this._dragging = true;
  }

  private _dragMove(ev: PointerEvent, min: number, max: number): void {
    if (this._dragging) this._pendingTarget = this._ringValue(ev, min, max);
  }

  private _dragEnd(): void {
    if (!this._dragging) return;
    this._dragging = false;
    if (this._pendingTarget !== undefined) this._commitTarget(this._pendingTarget);
  }

  // --------------------------------------------------------------- render

  protected render() {
    const cfg = this._config;
    if (!cfg || !this.hass) return nothing;
    const entity = this._entity(cfg.entity);
    if (!entity) {
      return html`<ha-card>
        <div class="missing">${this._t('missing_entity')}: ${cfg.entity}</div>
      </ha-card>`;
    }

    const related = this._related;
    const left = dryMinutes(this.hass, related);
    const cardState = computeState(entity, left);
    const cleaning = cardState === 'clean_sleep' || cardState === 'clean_strong';
    const active = cardState !== 'off' && cardState !== 'unavailable';
    const classes = [`s-${cardState}`, `l-${this._layout}`, cleaning ? 'cleaning' : '', active ? 'active' : ''].join(
      ' ',
    );
    const header = (showValue: boolean, showBadge = true) =>
      this._renderHeader(this._statusText(cardState, entity, left), entity, showValue, showBadge);
    const modes = this._renderModes(cardState, entity, left);
    const chips = this._renderChips(related);

    let body: TemplateResult;
    switch (this._layout) {
      case 'compact':
        body = html`
          ${header(true)} ${this._renderBar(cardState, entity)} ${this._renderTarget(cardState, entity)} ${modes}
          ${chips}
        `;
        break;
      case 'tank':
        body = html`
          <div class="tank-row">
            ${this._renderTank(cardState, entity)}
            <div class="tank-info">${header(false, false)} ${chips}</div>
          </div>
          ${this._renderTarget(cardState, entity)} ${modes}
        `;
        break;
      default:
        body = html`
          ${header(false)} ${this._renderRing(cardState, entity)} ${this._renderTarget(cardState, entity)} ${modes}
          ${chips}
        `;
    }
    return html`<ha-card class=${classes}>${body}</ha-card>`;
  }

  private _renderHeader(status: string, entity: HassEntity, showValue: boolean, showBadge: boolean) {
    const name = this._config!.name ?? entity.attributes.friendly_name ?? this._config!.entity;
    const humidity = currentHumidity(entity);
    return html`
      <div
        class="header"
        role="button"
        tabindex="0"
        @click=${this._moreInfo}
        @keydown=${(ev: KeyboardEvent) => ev.key === 'Enter' && this._moreInfo()}
      >
        ${showBadge ? html`<div class="badge">${icon(mdiAirHumidifier)}</div>` : nothing}
        <div class="titles">
          <div class="title">${name}</div>
          <div class="status">${status}</div>
        </div>
        ${showValue ? html`<div class="big">${humidity ?? '–'}<small>%</small></div>` : nothing}
      </div>
    `;
  }

  private _renderRing(cardState: CardState, entity: HassEntity) {
    const humidity = currentHumidity(entity);
    const filled = (RING_ARC * clamp(humidity ?? 0, 0, 100)) / 100;
    const [min, max] = humidityRange(entity);
    const target = this._target(entity);
    const angle = ((RING_START + (RING_SWEEP * target) / 100) * Math.PI) / 180;
    const hx = 100 + RING_R * Math.cos(angle);
    const hy = 100 + RING_R * Math.sin(angle);
    const rotate = `rotate(${RING_START} 100 100)`;

    return html`
      <div class="ring-wrap">
        <svg
          class="ring ${this._dragging ? 'dragging' : ''}"
          viewBox="0 0 200 172"
          role="img"
          aria-label="${humidity ?? '–'}%"
        >
          <circle
            class="track"
            cx="100"
            cy="100"
            r=${RING_R}
            stroke-dasharray="${RING_ARC} ${RING_C}"
            transform=${rotate}
          ></circle>
          <circle
            class="value"
            cx="100"
            cy="100"
            r=${RING_R}
            stroke-dasharray="${filled} ${RING_C}"
            transform=${rotate}
          ></circle>
          ${cardState === 'constant'
            ? svg`
                <circle class="handle" cx=${hx} cy=${hy} r="9"></circle>
                <circle
                  class="handle-hit"
                  cx=${hx}
                  cy=${hy}
                  r="20"
                  @pointerdown=${this._dragStart}
                  @pointermove=${(ev: PointerEvent) => this._dragMove(ev, min, max)}
                  @pointerup=${this._dragEnd}
                  @pointercancel=${this._dragEnd}
                ></circle>`
            : nothing}
        </svg>
        <div class="ring-center">
          <div class="ring-value">${humidity ?? '–'}<small>%</small></div>
          <div class="ring-caption">
            ${this._dragging ? `${this._t('target_short')} ${target}%` : this._t('humidity_now')}
          </div>
        </div>
      </div>
    `;
  }

  private _renderBar(cardState: CardState, entity: HassEntity) {
    const humidity = clamp(currentHumidity(entity) ?? 0, 0, 100);
    const target = this._target(entity);
    const constant = cardState === 'constant';
    return html`
      <div class="bar">
        <div class="bar-fill" style="width:${humidity}%"></div>
        ${constant ? html`<div class="bar-target" style="left:${target}%"></div>` : nothing}
      </div>
      <div class="bar-scale">
        <span>0%</span>
        <span>${constant ? `${this._t('target_short')} ${target}%` : ''}</span>
        <span>100%</span>
      </div>
    `;
  }

  private _renderTank(cardState: CardState, entity: HassEntity) {
    const humidity = currentHumidity(entity);
    const level = clamp(humidity ?? 0, 0, 100);
    return html`
      <div class="tank" @click=${this._moreInfo}>
        <div class="water" style="height:${level}%">
          <svg class="wave" viewBox="0 0 200 10" preserveAspectRatio="none">
            <path d="M0 10V5Q25 0 50 5T100 5T150 5T200 5V10Z"></path>
          </svg>
        </div>
        ${cardState === 'constant'
          ? html`<div class="tank-target" style="bottom:${this._target(entity)}%"></div>`
          : nothing}
        <div class="tank-value">${humidity ?? '–'}%</div>
      </div>
    `;
  }

  private _renderTarget(cardState: CardState, entity: HassEntity) {
    if (cardState !== 'constant') return nothing;
    const [min, max] = humidityRange(entity);
    const target = this._target(entity);
    return html`
      <label class="target">
        <span>${this._t('target')}</span>
        <input
          type="range"
          min=${min}
          max=${max}
          step="1"
          .value=${String(target)}
          @input=${this._sliderInput}
          @change=${this._sliderChange}
        />
        <output>${target}%</output>
      </label>
    `;
  }

  private _modeButton(active: boolean, path: string, label: string, action: () => void, wide = false) {
    return html`
      <button
        class="mode ${active ? 'active' : ''} ${wide ? 'wide' : ''}"
        aria-pressed=${active ? 'true' : 'false'}
        @click=${action}
      >
        ${icon(path)}<span>${label}</span>
      </button>
    `;
  }

  private _renderModes(cardState: CardState, entity: HassEntity, left: number) {
    const clean = cleanModes(entity);
    const cleanLabel = (mode: CleanMode) =>
      cardState === mode && left > 0 ? `${this._t(mode)} · ${left} ${this._t('min')}` : this._t(mode);

    return html`
      <div class="modes">
        ${this._modeButton(cardState === 'off' || cardState === 'fan', mdiPower, this._t('off'), () =>
          this._turnOff(),
        )}
        ${this._modeButton(cardState === 'constant', mdiWaterPercent, this._t('constant'), () =>
          this._setMode('constant'),
        )}
        ${this._modeButton(cardState === 'sleep', mdiWeatherNight, this._t('sleep'), () => this._setMode('sleep'))}
        ${this._modeButton(cardState === 'strong', mdiWeatherWindy, this._t('strong'), () =>
          this._setMode('strong'),
        )}
      </div>
      ${clean.length
        ? html`<div class="clean">
            ${clean.map((mode) =>
              this._modeButton(cardState === mode, mdiShimmer, cleanLabel(mode), () => this._setMode(mode), true),
            )}
          </div>`
        : nothing}
    `;
  }

  private _renderChips(related: Related) {
    const chips: TemplateResult[] = [];

    const water = this._entity(related.water);
    if (water && water.state !== 'unavailable' && water.state !== 'unknown') {
      const ok = water.state !== 'on';
      chips.push(html`
        <span class="chip ${ok ? '' : 'warn'}">
          ${icon(ok ? mdiWater : mdiWaterAlert)} ${ok ? this._t('water_ok') : this._t('water_low')}
        </span>
      `);
    }

    const filter = this._entity(related.filter);
    if (filter) {
      const life = Number(filter.state);
      const known = Number.isFinite(life);
      const warn = known && life < (this._config!.filter_warning ?? 15);
      chips.push(html`
        <span class="chip ${warn ? 'warn' : ''}">
          ${icon(mdiAirFilter)} ${this._t('filter')} ${known ? `${Math.round(life)}%` : '–'}
        </span>
      `);
    }

    const lock = this._entity(related.lock);
    if (lock) {
      const on = lock.state === 'on';
      chips.push(html`
        <button
          class="chip ${on ? 'on' : ''}"
          aria-pressed=${on ? 'true' : 'false'}
          @click=${() => this._toggle(lock.entity_id)}
        >
          ${icon(on ? mdiLock : mdiLockOpenVariant)} ${this._t('lock')}
        </button>
      `);
    }

    const screen = this._entity(related.screen);
    if (screen) {
      const on = screen.state === 'on';
      chips.push(html`
        <button
          class="chip ${on ? 'on' : ''}"
          aria-pressed=${on ? 'true' : 'false'}
          @click=${() => this._toggle(screen.entity_id)}
        >
          ${icon(on ? mdiLightbulbOn : mdiLightbulbOutline)} ${this._t('screen')}
        </button>
      `);
    }

    return chips.length ? html`<div class="chips">${chips}</div>` : nothing;
  }
}
