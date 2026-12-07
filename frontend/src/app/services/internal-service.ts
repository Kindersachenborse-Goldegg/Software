import { inject, Injectable } from "@angular/core";
import { Observable } from "rxjs";
import { ImportItemModel, InternalItemModel, ReceiptModel, SellItemModel } from "../models";
import { ApiService, Resource } from "./api-service";

@Injectable({
    providedIn: 'root',
})
export class InternalService {
    private apiService = inject(ApiService);
    /**
       * import an article
       */
    public importItem(model: ImportItemModel): Observable<Resource<InternalItemModel, null>> {
        const resource = this.apiService.post<ImportItemModel, InternalItemModel, null>(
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
    public searchForItem(query: string): Observable<Resource<InternalItemModel[]>> {
        const resource = this.apiService.get<InternalItemModel[]>(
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
    public createReceipt(): Observable<Resource<ReceiptModel, null>> {
        const resource = this.apiService.post<null, ReceiptModel, null>(
            "/internal/receipt",
            null,
            null,
            {});

        return resource;
    }

    /**
       * sell an item
       */
    public sellItem(receiptId: number, item: SellItemModel): Observable<Resource<ReceiptModel, null>> {
        const resource = this.apiService.post<SellItemModel, ReceiptModel, null>(
            "/internal/receipt/" + receiptId,
            null,
            item,
            {
                501: "Rechnung nicht gefunden",
                404: "Artikel nicht gefunden",
                410: "Artikel wurde nicht importiert",
                306: "Artikel bereits verkauft"
            });

        return resource;
    }

    /**
       * unsell an item
       */
    public unsellItem(receiptId: number, item: SellItemModel): Observable<Resource<ReceiptModel, null>> {
        const resource = this.apiService.delete<ReceiptModel, null>(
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
    public getReceipt(receiptId: number): Observable<Resource<ReceiptModel, null>> {
        const resource = this.apiService.get<ReceiptModel, null>(
            "/internal/receipt/" + receiptId,
            null,
            {
                501: "Rechnung nicht gefunden"
            });

        return resource;
    }
}