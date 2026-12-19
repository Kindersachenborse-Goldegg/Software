import { CurrencyPipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { ArticleList, ArticleListConfig, BEAN, LINK, STATE, VALUE } from '../../../components/article-list/article-list';
import { FullscreenSpinner } from '../../../components/fullscreen-spinner/fullscreen-spinner';
import { InternalItemWithReceiptModel, InternalListWithItemsModel } from '../../../models';
import { Resource } from '../../../services/api-service';
import { InternalService } from '../../../services/internal-service';

@Component({
  selector: 'internal-list-page',
  imports: [ArticleList, FullscreenSpinner],
  templateUrl: './internal-list-page.html',
  styleUrl: './internal-list-page.css',
})
export class InternalListPage {
  public items = signal<InternalItemWithReceiptModel[]>([])
  public resource = signal<Resource<InternalListWithItemsModel, null> | null>(null);

  private internalService = inject(InternalService);
  private route = inject(ActivatedRoute);
  private currencyPipe = inject(CurrencyPipe);

  public config: ArticleListConfig<InternalItemWithReceiptModel> = {
    values: [BEAN.itemState,

    VALUE.positionInList,
    VALUE.name,
    VALUE.size,
    VALUE.price(this.currencyPipe),
    VALUE.barcode,

    STATE.deleted,

    LINK.receipt],
    actionButtons: [
      {
        type: "danger",
        text: "bi-trash",
        click: (item: InternalItemWithReceiptModel, event: MouseEvent) => {
          const obs = this.internalService.modifyItem(item.barcode, { deleted: true });
          obs.subscribe(l => {
            if (l.state == "done") {
              this.items.set(l.value.items);
            }
          })
          return obs;
        },
        when: (item: InternalItemWithReceiptModel) => !item.deleted
      },

      {
        type: "success",
        text: "bi-arrow-counterclockwise",
        click: (item: InternalItemWithReceiptModel, event: MouseEvent) => {
          const obs = this.internalService.modifyItem(item.barcode, { deleted: false });
          obs.subscribe(l => {
            if (l.state == "done") {
              this.items.set(l.value.items);
            }
          })
          return obs;
        },
        when: (item: InternalItemWithReceiptModel) => item.deleted
      }
    ]
  }

  constructor() {
    this.route.paramMap.subscribe(param => {
      const obs = this.internalService.getList(parseInt(param.get("id") ?? ""));
      obs.subscribe(o => {
        this.resource.set(o);
        if (o.state == "done") {
          this.items.set(o.value.items);
        }
      })
    })

  }
}
