import { inject, Injectable } from "@angular/core";
import { Observable } from "rxjs";
import { InternalImportItemRequest, InternalItemWithListAndReceiptModel, InternalItemWithListModel, InternalListWithItemsModel, InternalReceiptModelWithVouchersAndItems, InternalSellItemRequest, InternalUserWithListModel, PublicModifyItemRequest, PublicPrintListResponse } from "../models";
import { ApiService, Resource } from "./api-service";

@Injectable({
    providedIn: 'root',
})
export class InternalService {
    private apiService = inject(ApiService);
    /**
       * import an article
       */
    public importItem(model: InternalImportItemRequest): Observable<Resource<InternalItemWithListModel, null>> {
        const resource = this.apiService.post<InternalImportItemRequest, InternalItemWithListModel, null>(
            "/internal/import",
            null,
            model,
            {
                404: "Artikel nicht gefunden",
                410: "Artikel wurde vom Verkäufer gelöscht",
                306: "Artikel bereits importiert"
            });

        return resource;
    }

    /**
       * search for an article
       */
    public searchForItem(query: string): Observable<Resource<InternalItemWithListAndReceiptModel[]>> {
        const resource = this.apiService.get<InternalItemWithListAndReceiptModel[]>(
            "/internal/search",
            [], {},
            {
                query: query
            });

        return resource;
    }

    /**
       * create a receipt
       */
    public createReceipt(): Observable<Resource<InternalReceiptModelWithVouchersAndItems, null>> {
        const resource = this.apiService.post<null, InternalReceiptModelWithVouchersAndItems, null>(
            "/internal/receipt",
            null,
            null,
            {});

        return resource;
    }

    /**
       * sell an item
       */
    public sellItem(receiptId: number, item: InternalSellItemRequest): Observable<Resource<InternalReceiptModelWithVouchersAndItems, null>> {
        const resource = this.apiService.post<InternalSellItemRequest, InternalReceiptModelWithVouchersAndItems, null>(
            "/internal/receipt/" + receiptId,
            null,
            item,
            {
                404: "Rechnung/Artikel nicht gefunden",
                409: "Artikel wurde nicht importiert",
                410: "Artikel bereits verkauft"
            });

        return resource;
    }

    /**
       * unsell an item
       */
    public unsellItem(receiptId: number, item: InternalSellItemRequest): Observable<Resource<InternalReceiptModelWithVouchersAndItems, null>> {
        const resource = this.apiService.delete<InternalReceiptModelWithVouchersAndItems, null>(
            "/internal/receipt/" + receiptId + "/" + item.barcode,
            null,
            {
                501: "Rechnung nicht gefunden",
                410: "Artikel nicht in dieser rechnung enthalten"
            });

        return resource;
    }

    /**
       * read receipt based on id
       */
    public getReceipt(receiptId: number): Observable<Resource<InternalReceiptModelWithVouchersAndItems, null>> {
        const resource = this.apiService.get<InternalReceiptModelWithVouchersAndItems, null>(
            "/internal/receipt/" + receiptId,
            null,
            {
                501: "Rechnung nicht gefunden"
            });

        return resource;
    }

    /**
       * get all users
       */
    public getSellers(): Observable<Resource<InternalUserWithListModel[]>> {
        const resource = this.apiService.get<InternalUserWithListModel[]>(
            "/internal/sellers",
            [],
            {});

        return resource;
    }

    /**
       * get a list detail
       */
    public getList(id: number): Observable<Resource<InternalListWithItemsModel, null>> {
        const resource = this.apiService.get<InternalListWithItemsModel, null>(
            "/internal/list/" + id,
            null,
            {});

        return resource;
    }

    /**
       * change the deletion state of an item
       */
    public modifyItem(itemId: number, data: PublicModifyItemRequest): Observable<Resource<InternalListWithItemsModel, null>> {
        const resource = this.apiService.post<PublicModifyItemRequest, InternalListWithItemsModel, null>(`/internal/item/${itemId}`, null, data)

        return resource;
    }

    public printReceipt(receiptId: number): Observable<Resource<PublicPrintListResponse, null>> {
        const resource = this.apiService.post<null, PublicPrintListResponse, null>(`/internal/receipt/${receiptId}/print`, null, null)

        return resource;
    }
}