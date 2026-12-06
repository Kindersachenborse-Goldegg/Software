import { inject, Injectable } from "@angular/core";
import { Observable } from "rxjs";
import { ImportItemModel, InternalItemModel } from "../models";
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
}