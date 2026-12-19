import { CurrencyPipe } from '@angular/common';
import { Component, computed, effect, inject, signal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { ArticleList, ArticleListConfig, BEAN, LINK, STATE, VALUE } from '../../../components/article-list/article-list';
import { FullscreenSpinner } from '../../../components/fullscreen-spinner/fullscreen-spinner';
import { InternalItemWithListAndReceiptModel } from '../../../models';
import { Resource } from '../../../services/api-service';
import { InternalService } from '../../../services/internal-service';

@Component({
  selector: 'internal-search-page',
  imports: [FullscreenSpinner, ArticleList],
  templateUrl: './internal-search-page.html',
  styleUrl: './internal-search-page.css',
})
export class InternalSearchPage {
  private activeRoute = inject(ActivatedRoute);
  private currencyPipe = inject(CurrencyPipe);
  private internalService = inject(InternalService);
  private router = inject(Router);
  public query = signal<string | null>(null);

  public resource = signal<Resource<InternalItemWithListAndReceiptModel[]> | null>(null);
  public result = computed(() => this.resource()?.value || [])

  public config: ArticleListConfig<InternalItemWithListAndReceiptModel> = {
    actionButtons: [],
    values: [
      BEAN.itemState,

      VALUE.positionInList,
      VALUE.name,
      VALUE.size,
      VALUE.price(this.currencyPipe),
      VALUE.barcode,

      STATE.deleted,

      LINK.list,
      LINK.receipt
    ]
  }

  constructor() {
    this.activeRoute.queryParamMap.subscribe((map) => {
      const query = map.get("query");
      if (!query) {
        this.router.navigate(["/internal"], { replaceUrl: true })
        return;
      }

      this.query.set(query);
    })

    effect(() => {
      const query = this.query();
      if (query === null) return;

      this.internalService.searchForItem(query).subscribe(o => {
        this.resource.set(o);
      })
    })
  }
}
