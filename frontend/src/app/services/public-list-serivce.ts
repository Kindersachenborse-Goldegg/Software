import { inject, Injectable, signal } from '@angular/core';
import { Observable } from 'rxjs';
import { PublicCreateItemRequest, PublicListWithItemsModel, PublicModifyItemRequest, PublicPrintListResponse } from '../models';
import { ApiService, Resource } from './api-service';

const INVALID_LIST: PublicListWithItemsModel = {
  id: -1,
  userId: -1,
  name: "INVALID_LIST",
  maxItemCount: -1,
  items: []
}

const INVALID_PRINT: PublicPrintListResponse = {
  unauthenticatedUrl: "https://google.com/thatdidntwork"
}

@Injectable({
  providedIn: 'root',
})
export class PublicListSerivce {
  private apiService = inject(ApiService)

  private _myLists = signal<PublicListWithItemsModel[]>([]);

  public myLists = this._myLists.asReadonly();
  public resource = signal<Resource<PublicListWithItemsModel[]> | null>(null);


  constructor() {
    this.apiService.get<PublicListWithItemsModel[]>("/list", []).subscribe(resource => {
      this._myLists.set(resource.value)
      this.resource.set(resource);
    })
  }

  /**
   * create a new list
   */
  public createNewList(): Observable<Resource<PublicListWithItemsModel[]>> {
    const resource = this.apiService.post<null, PublicListWithItemsModel[]>("/list", [], null, {
      403: "leider ist kein Platz mehr vorhanden"
    });
    resource.subscribe(resource => {
      if (resource.state == "done") {
        this._myLists.set(resource.value)
      }
    })

    return resource;
  }

  /**
   * add an item to a list
   */
  public addItemToList(listId: number, item: PublicCreateItemRequest): Observable<Resource<PublicListWithItemsModel>> {
    const resource = this.apiService.post<PublicCreateItemRequest, PublicListWithItemsModel>(`/list/${listId}`, INVALID_LIST, item)
    resource.subscribe(resource => {
      if (resource.state == "done") {
        // replace the old list with the new one
        this._myLists.update(l => [...l.filter(li => li.id !== listId), resource.value].sort((a, b) => a.id - b.id))
      }
    })
    return resource;
  }

  /**
   * change the deletion state of an item
   */
  public modifyItem(itemId: number, data: PublicModifyItemRequest): Observable<Resource<PublicListWithItemsModel>> {
    const resource = this.apiService.post<PublicModifyItemRequest, PublicListWithItemsModel>(`/item/${itemId}`, INVALID_LIST, data)
    resource.subscribe(resource => {
      if (resource.state == "done") {
        // replace the old list with the new one
        this._myLists.update(l => [...l.filter(li => li.id !== resource.value.id), resource.value].sort((a, b) => a.id - b.id))
      }
    })
    return resource;
  }

  public printList(listId: number): Observable<Resource<PublicPrintListResponse>> {
    const resource = this.apiService.post<null, PublicPrintListResponse>(`/list/${listId}/print`, INVALID_PRINT, null)

    return resource;
  }
}