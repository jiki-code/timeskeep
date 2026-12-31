import { Component, forwardRef, Input } from '@angular/core';
import { ControlValueAccessor, FormsModule, NG_VALUE_ACCESSOR } from '@angular/forms';
import { FlatpickrDirective } from 'angularx-flatpickr';
import monthSelectPlugin from 'flatpickr/dist/plugins/monthSelect';

@Component({
  selector: 'app-date-picker',
  standalone: true,
  imports: [FormsModule, FlatpickrDirective],
  providers: [{
    provide: NG_VALUE_ACCESSOR,
    useExisting: forwardRef(() => DatePickerComponent),
    multi: true,
  }],
  template: `
    <input
      class="date-picker-input"
      type="text"
      mwlFlatpickr
      [ngModel]="value"
      [ngModelOptions]="standaloneOptions"
      (ngModelChange)="updateValue($event)"
      [dateFormat]="mode === 'month' ? 'Y-m' : 'Y-m-d'"
      [altFormat]="mode === 'month' ? 'F Y' : 'd/m/Y'"
      [plugins]="mode === 'month' ? monthPlugins : emptyPlugins"
      [altInput]="true"
      altInputClass="date-picker-visible"
      [clickOpens]="true"
      [allowInput]="false"
      [disabled]="disabled"
      [placeholder]="placeholder || (mode === 'month' ? 'Chọn tháng' : 'Chọn ngày')"
      [attr.aria-label]="ariaLabel || (mode === 'month' ? 'Chọn tháng' : 'Chọn ngày')"
      (blur)="markTouched()"
    />
  `,
  styles: [`
    :host { display:block; width:100%; }
    .date-picker-input { box-sizing:border-box;width:100%;min-height:40px;padding:8px 40px 8px 12px;border:1px solid #dbe3ee;border-radius:10px;background-color:#fff;color:#172033;font:inherit;cursor:pointer;transition:border-color .15s ease,box-shadow .15s ease; }
    .date-picker-input:hover { border-color:#94a3b8; }
    .date-picker-input:focus { outline:none;border-color:#4f46e5;box-shadow:0 0 0 3px rgba(79,70,229,.12); }
    .date-picker-input:disabled { cursor:not-allowed;background-color:#f1f5f9;opacity:.7; }
  `],
})
export class DatePickerComponent implements ControlValueAccessor {
  @Input() mode: 'date' | 'month' = 'date';
  @Input() placeholder = '';
  @Input() ariaLabel = '';

  value = '';
  disabled = false;
  readonly standaloneOptions = { standalone: true };
  readonly emptyPlugins: any[] = [];
  readonly monthPlugins = [monthSelectPlugin({ shorthand: true, dateFormat: 'Y-m', altFormat: 'F Y' })];

  private onChange: (value: string) => void = () => {};
  private onTouched: () => void = () => {};

  writeValue(value: string | null): void {
    this.value = value || '';
  }

  registerOnChange(fn: (value: string) => void): void {
    this.onChange = fn;
  }

  registerOnTouched(fn: () => void): void {
    this.onTouched = fn;
  }

  setDisabledState(disabled: boolean): void {
    this.disabled = disabled;
  }

  updateValue(value: string): void {
    this.value = value || '';
    this.onChange(this.value);
  }

  markTouched(): void {
    this.onTouched();
  }
}
