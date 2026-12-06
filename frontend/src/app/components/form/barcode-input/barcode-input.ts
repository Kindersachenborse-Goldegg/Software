import { Component, effect, HostListener, input, model, output, signal } from '@angular/core';
import { FormField } from '@angular/forms/signals';
import { Html5Qrcode } from 'html5-qrcode';
import { ErrorList } from '../../error-list/error-list';
import { BaseInput } from '../base-input/base-input';

@Component({
  imports: [],
  template: '',
})
export class BaseBarcodeInput<T> extends BaseInput<T> {
  public placeholder = input<string>("");
  public type = signal<string>("number");
  public label = input.required<string>();
  public submit = output();

  public isOpen = model<boolean>(false);
  public isOpenView = signal<boolean>(false);

  private tempValue = "";
  private qrCodeScanner: Html5Qrcode | null = null;
  private lastValue = "";
  private lastValueTimer = -1;

  constructor() {
    super();

    effect(() => {
      if (this.isOpen()) {
        this.isOpenView.set(true)
        if (this.qrCodeScanner === null) {
          queueMicrotask(() => {
            this.qrCodeScanner = new Html5Qrcode("scan")
            this.qrCodeScanner.start(
              { facingMode: "environment" },
              { fps: 10, qrbox: { width: 200, height: 100 } },
              (text: any, result: any) => {
                if (this.lastValue !== text) {
                  this.lastValue = text;
                  if (this.lastValueTimer !== -1) {
                    clearTimeout(this.lastValueTimer)
                    this.lastValueTimer = -1;
                  }
                  this.lastValueTimer = setTimeout(() => {
                    this.lastValue = ""
                  }, 2000)
                  this.setValue(text);
                }
              },
              (failure: any, b: any) => { }).then(() => {
                console.log("QR-Started")
                document.getElementById("scan")!.style.position = "";
              })
          })
        }

      } else {
        if (this.qrCodeScanner !== null) {
          this.qrCodeScanner.stop();
          this.qrCodeScanner = null;
        }

        this.isOpenView.set(false)
      }
    })
  }

  toggleVisibility() {
    this.isOpen.update(o => !o);
  }

  setValue(text: string) {
    throw new Error("not implemented")
  }

  @HostListener("window:keypress", ['$event'])
  onKeyPress(ev: KeyboardEvent) {
    if (ev.target instanceof HTMLInputElement) {
      return;
    }
    if (ev.keyCode == 13) {
      if (this.tempValue) {
        this.setValue(this.tempValue)
      }
      this.tempValue = ""
      this.submit.emit()
      return;
    }
    this.tempValue += ev.key;
  }
}



@Component({
  selector: 'barcode-input',
  imports: [FormField, ErrorList],
  templateUrl: './barcode-input.html',
  styleUrl: './barcode-input.css',
})
export class BarcodeInput extends BaseBarcodeInput<number> {
  constructor() {
    super();
    this.type.set("number")
  }

  override setValue(text: string) {
    this.formField2()().value.set(parseInt(text) as any)
    this.submit.emit()
  }
}

@Component({
  selector: 'barcode-string-input',
  imports: [FormField, ErrorList],
  templateUrl: './barcode-input.html',
  styleUrl: './barcode-input.css',
})
export class BarcodeStringInput extends BaseBarcodeInput<string> {
  constructor() {
    super();
    this.type.set("text")
  }

  override setValue(text: string) {
    this.formField2()().value.set(text as any)
    this.submit.emit()
  }
}