import { CurrencyPipe } from '@angular/common';
import { Component, computed, input, signal, WritableSignal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Observable } from 'rxjs';
import { Resource } from '../../services/api-service';
import { Bean } from '../bean/bean';
import { Button } from '../form/button/button';
import { LoadingSpinner } from '../loading-spinner/loading-spinner';

@Component({
  selector: 'article-list',
  imports: [Button, LoadingSpinner, RouterLink, Bean],
  templateUrl: './article-list.html',
  styleUrl: './article-list.css',
})
export class ArticleList<T extends { barcode: number }> {
  public readonly config = input.required<ArticleListConfig<T>>();
  public items = input.required<T[]>();
  public resources = computed<{ [index: number]: WritableSignal<Resource<any> | null> }>(() => Object.fromEntries(this.items().map(a => [a.barcode, signal(null)])))

  public stateValues = computed(() => this.config().values.filter(v => v.type === "state"))
  public textValues = computed(() => this.config().values.filter(v => v.type !== "state"))
  public actions = computed(() => this.config().actionButtons)

  public runOnClick(action: Action<T>, item: T, event: MouseEvent) {
    const observable = action.click(item, event);
    const res = this.resources()[item.barcode];
    observable.subscribe(o => {
      res.set(o);
    });
  }
  public getClassListFor(item: T) {
    const states = this.config().values.filter(v => v.type == "state");
    return states.map(state => state.getter(item))
  }
}

interface Action<T> {
  type: "danger" | "warning" | "info" | "success" | "neutral",
  text: string,
  click: (item: T, event: MouseEvent) => Observable<Resource<any>>
  when?: ((item: T) => boolean) | undefined,
  disabled?: ((item: T) => boolean) | undefined
}

type ValueEntryConfig<T> =
  {
    type: "value"
    getter: (item: T) => string
    name: string
    columnClass?: string;
  } | {
    type: "link"
    getter: (item: T) => { value: string, target: string[] } | null
    name: string
    columnClass?: string;
  } | {
    type: "state"
    getter: (item: T) => string
  } | {
    type: "bean"
    getter: (item: T) => { value: string, class: string }
    name: string
    columnClass?: string;
  }

export interface ArticleListConfig<T> {
  values: ValueEntryConfig<T>[],
  actionButtons: Action<T>[]
}

const positionInList: ValueEntryConfig<{ positionInList: number }> = {
  type: "value",
  name: "Nr",
  columnClass: "position",
  getter: (item: { positionInList: number }) => item.positionInList + ""
}

const name: ValueEntryConfig<{ name: string }> = {
  type: "value",
  name: "Name",
  getter: (item) => item.name
}
const size: ValueEntryConfig<{ size: string }> = {
  type: "value",
  name: "Größe",
  getter: (item) => item.size
}
const barcode: ValueEntryConfig<{ barcode: number }> = {
  type: "value",
  name: "Barcode",
  getter: (item) => item.barcode + ""
}
const price: ((currencyPipe: CurrencyPipe) => ValueEntryConfig<{ price: number }>) = (currencyPipe) => {
  return {
    type: "value",
    name: "Preis",
    getter: (item) => currencyPipe.transform(item.price, "EUR", "symbol", "1.2-2", undefined)!
  }
}

const deleted: ValueEntryConfig<{ deleted: boolean }> = {
  type: "state",
  getter: (item) => item.deleted ? "deleted" : ""
}

const list: ValueEntryConfig<{ list: { name: string, id: number } }> = {
  type: "link",
  name: "Liste",
  getter: (item) => ({ value: item.list.name, target: ['/internal/list/', item.list.id + ""] })
}

const receipt: ValueEntryConfig<{
  receipt: {
    id: number,
    note: string,
    total: number
  } | null
}> = {
  type: "link",
  name: "Rechnung",
  getter: (item) => {
    if (item.receipt === null) return null;
    return { value: "#" + item.receipt.id, target: ['/internal/sell/', item.receipt.id + ""] }
  }
}

const itemState: ValueEntryConfig<{ imported: boolean, deleted: boolean, receipt: any | null }> = {
  type: "bean",
  name: "",
  getter: (item: { imported: boolean, deleted: boolean, receipt: any | null }) => {
    const state = { value: "bi-globe2", class: "red" };

    if (item.imported) {
      state.class = ""
      state.value = ""
    }

    if (item.receipt !== null) {
      state.class = "green"
      state.value = "bi-cash-coin"
    }

    if (item.deleted) {
      state.class = ""
      state.value = ""
    }

    return state
  }
}

export const VALUE = {
  positionInList,
  name,
  size,
  price,
  barcode
}

export const STATE = {
  deleted
}

export const LINK = {
  list,
  receipt
}

export const BEAN = {
  itemState
}