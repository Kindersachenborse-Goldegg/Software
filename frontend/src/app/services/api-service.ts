import { HttpClient, HttpErrorResponse, HttpParams, HttpResponse } from '@angular/common/http';
import { inject, Injectable, Injector, runInInjectionContext, signal } from '@angular/core';
import { Router } from '@angular/router';
import { lastValueFrom, Observable, ReplaySubject } from 'rxjs';
import { AuthService } from './auth-service';

export type ErrorCodes = { [key: number]: string }

export interface ApiError {
  errorText: string | "unknown"
  statusCode: number,
  rawResponse: HttpErrorResponse
}

export type Resource<T, U = T> =
  { state: "loading", error: null, value: U } |
  { state: "error", error: ApiError, value: U } |
  { state: "done", error: null, value: T }

const BASE_URL = `${location.protocol}//${location.hostname}:${location.port}/api`

export const getError = async <T>(resource: Observable<Resource<T>>): Promise<{ kind: 'serverError', message: string, raw: ApiError } | undefined> => {
  const response = await lastValueFrom(resource);
  if (response.state == "error") {
    return { kind: 'serverError', message: response.error.errorText, raw: response.error }
  }
  return undefined
}

export const getValue = async <T>(resource: Observable<Resource<T>>): Promise<T | undefined> => {
  const response = await lastValueFrom(resource);
  if (response.state == "done") {
    return response.value;
  }
  return undefined
}

@Injectable({
  providedIn: 'root',
})
export class ApiService {
  private httpClient = inject(HttpClient)
  private router = inject(Router);
  private injector = inject(Injector);

  /**
   * a list of all unexpected errors to show the user
   */
  public errorList = signal<ApiError[]>([]);

  private _observableToResource = <T, U = T>(response: Observable<HttpResponse<T>>, defaultValue: U, expectedErrorCodes: ErrorCodes = {}): Observable<Resource<T, U>> => {
    const subj = new ReplaySubject<Resource<T, U>>(5);

    subj.next({ state: "loading", error: null, value: defaultValue })

    response.subscribe({
      next: (res) => {
        subj.next({ state: "done", error: null, value: res.body! }) // we assume that the server must always send a body back
        subj.complete()
      },

      error: (err: HttpErrorResponse) => {
        let errorType = "unknown";

        for (const key in expectedErrorCodes) {
          const type = expectedErrorCodes[key];

          if (parseInt(key) === err.status) {
            errorType = type;
          }
        }

        const error: ApiError = {
          errorText: errorType,
          statusCode: err.status,
          rawResponse: err
        }

        if (errorType === "unknown") {
          if (error.statusCode === 401) {
            runInInjectionContext(this.injector, () => {
              const authService = inject(AuthService);
              localStorage.removeItem("token")
              authService.resetToken();
              this.router.navigate(["/"])
            })
          } else {
            this.errorList.update(l => [...l, error])
          }
        }
        subj.next({ state: "error", error, value: defaultValue })
        subj.complete()
      }
    })


    return subj;
  }

  /**
   * get a resource of type T
   * see post in {@link ApiService}
   */
  public get<T, U = T>(url: string, defaultValue: U, expectedErrorCodes?: ErrorCodes, params?: HttpParams | Record<string, string | number | boolean | readonly (string | number | boolean)[]> | undefined): Observable<Resource<T, U>> {
    const response = this.httpClient.get<T>(BASE_URL + url, {
      observe: 'response',
      cache: "no-cache",
      params: params
    })

    return this._observableToResource<T, U>(response, defaultValue, expectedErrorCodes);
  }

  /**
   * post a request
   * @param url the url without the base
   * @param defaultValue what value should the resource have when no response exists
   * @param body the body to send, must be of type R
   * @param expectedErrorCodes the error-codes which might legitimately be returned for this route, all others create a popup to warn the user. Example: {404: "this item was not found"} result.error.errorText will only ever have values which are in this object or 'unknown'
   * @returns the Resource as an Observable
   */
  public post<R, T, U = T>(url: string, defaultValue: U, body: R, expectedErrorCodes?: ErrorCodes): Observable<Resource<T, U>> {
    const response = this.httpClient.post<T>(BASE_URL + url, body, {
      observe: 'response',
      cache: "no-cache"
    })

    return this._observableToResource<T, U>(response, defaultValue, expectedErrorCodes);
  }

  /**
   * delete a resource of type T
   * see post in {@link ApiService}
   */
  public delete<T, U = T>(url: string, defaultValue: U, expectedErrorCodes?: ErrorCodes, params?: HttpParams | Record<string, string | number | boolean | readonly (string | number | boolean)[]> | undefined): Observable<Resource<T, U>> {
    const response = this.httpClient.delete<T>(BASE_URL + url, {
      observe: 'response',
      cache: "no-cache",
      params: params
    })

    return this._observableToResource<T, U>(response, defaultValue, expectedErrorCodes);
  }
}

