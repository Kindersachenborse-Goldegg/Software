import { CurrencyPipe, Location } from '@angular/common';
import { Component, computed, effect, inject, signal } from '@angular/core';
import { form, FormRoot, required, submit } from '@angular/forms/signals';
import { ActivatedRoute, Router } from '@angular/router';
import { ArticleList, ArticleListConfig, VALUE } from '../../../components/article-list/article-list';
import { ErrorList } from '../../../components/error-list/error-list';
import { BarcodeStringInput } from '../../../components/form/barcode-input/barcode-input';
import { Button } from '../../../components/form/button/button';
import { FullscreenSpinner } from '../../../components/fullscreen-spinner/fullscreen-spinner';
import { LoadingSpinner } from '../../../components/loading-spinner/loading-spinner';
import { InternalItemModel, ReceiptModel, ReceiptVoucherModel, SellItemModel } from '../../../models';
import { getError, getValue, Resource } from '../../../services/api-service';
import { InternalService } from '../../../services/internal-service';
import { SoundService } from '../../../services/sound-service';

@Component({
  selector: 'app-internal-sell-page',
  imports: [BarcodeStringInput, Button, FormRoot, LoadingSpinner, FullscreenSpinner, ErrorList, ArticleList, CurrencyPipe],
  templateUrl: './internal-sell-page.html',
  styleUrl: './internal-sell-page.css',
})
export class InternalSellPage {
  private activeRoute = inject(ActivatedRoute);
  private internalService = inject(InternalService);
  private currencyPipe = inject(CurrencyPipe);
  private soundService = inject(SoundService);
  private router = inject(Router);
  private location = inject(Location);

  public receiptId = signal<number | null>(null);
  public resource = signal<Resource<any> | null>(null);
  public fullscreenResource = signal<Resource<any> | null>(null);
  public receiptModel = signal<ReceiptModel | null>(null);

  public sum = computed(() => {
    if (this.receiptModel() === null) return 0;
    return this.receiptModel()!.items.map(i => i.price).reduce((p, c) => p + c, 0) - this.receiptModel()!.vouchers.map(i => i.discount).reduce((p, c) => p + c, 0)
  })

  public config: ArticleListConfig<InternalItemModel> = {
    values: [
      VALUE.name,
      VALUE.size,
      VALUE.price(this.currencyPipe)
    ],
    actionButtons: [
      {
        type: "danger",
        text: "bi-x-lg",
        click: (item: InternalItemModel) => {
          const obs = this.internalService.unsellItem(this.receiptId()!, {
            barcode: String(item.barcode),
          });
          obs.subscribe(o => {
            if (o.state === "done") {
              this.receiptModel.set(o.value);
            }
          })
          return obs
        }
      }
    ]
  }

  private model = signal<SellItemModel>({ barcode: "" })
  public form = form(this.model, (schemaPath) => {
    required(schemaPath.barcode, { message: "Bardcode muss angegeben werden" })
  }, {
    submission: {
      action: async (fieldTree) => {
        if (this.receiptId() === null) {
          let o = this.internalService.createReceipt();
          o.subscribe(o => this.resource.set(o))

          let error = await getError(o);
          if (error) return error;

          let val = (await getValue(o))!;
          this.receiptModel.set(val);
          this.receiptId.set(val.id);
          this.location.replaceState("/internal/sell/" + val.id)
        }

        const res = this.internalService.sellItem(this.receiptId()!, fieldTree().value());
        res.subscribe(o => this.resource.set(o))

        let error = await getError(res);
        if (error) {
          this.soundService.playErr();
          return error
        };

        const val = (await getValue(res))!;
        this.soundService.playOk();
        this.receiptModel.set(val);

        fieldTree().reset({ barcode: "" })
        return null;
      }
    }
  });

  constructor() {
    this.activeRoute.paramMap.subscribe(pm => {
      const v = parseInt(pm.get("id") || "");
      if (!Number.isNaN(v)) {
        this.receiptId.set(v)
      }
    })

    effect(() => {
      const receiptId = this.receiptId();
      if (receiptId === null) return;
      if (this.resource() === null) {
        const resource = this.internalService.getReceipt(receiptId);
        resource.subscribe(o => {
          this.fullscreenResource.set(o);
          if (o.state == "done") {
            this.receiptModel.set(o.value);
          } else if (o.state === "error") {
            this.router.navigate(["/internal", "sell"], { replaceUrl: true })
          }
        })
      }
    })
  }

  public submit() {
    submit(this.form);
  }

  public removeVoucher(voucher: ReceiptVoucherModel) {
    const receiptId = this.receiptId();
    if (receiptId === null) return;
    const obs = this.internalService.unsellItem(receiptId, { barcode: voucher.code });
    obs.subscribe(o => {
      this.resource.set(o);
      if (o.state === "done") {
        this.receiptModel.set(o.value);
      }
    });
  }
}
