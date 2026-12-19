import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { BasicUserReadModel, LoginRequest, LoginResponse } from '../models';
import { ApiService, Resource } from './api-service';

@Injectable({
  providedIn: 'root',
})
export class AuthService {
  private authToken: string | null = null
  public userData: Observable<Resource<BasicUserReadModel, null>> | null = null;

  private apiService = inject(ApiService);

  public getAuthToken(): string | null {
    return this.authToken;
  }

  public resetToken() {
    localStorage.removeItem("token")
    this.authToken = null;
    this.userData = null
  }

  constructor() {
    this.authToken = localStorage.getItem("token");
    if (this.authToken) {
      queueMicrotask(() => this._readData());
    }
  }

  /**
   * login
   */
  public login(loginData: LoginRequest): Observable<Resource<LoginResponse>> {
    const resource = this.apiService.post<LoginRequest, LoginResponse>(
      "/login",
      { token: "invalid" },
      loginData,
      {
        401: "Benutzername oder Passwort inkorrekt"
      });

    resource.subscribe(res => {
      if (res.state === "done") {
        this.authToken = res.value.token;
        localStorage.setItem("token", res.value.token)
        this._readData();
      }
    })

    return resource;
  }

  /** read the info of the current user */
  public getMyData(): Observable<Resource<BasicUserReadModel, null>> {
    const resource = this.apiService.get<BasicUserReadModel, null>("/me", null, {});

    return resource;
  }

  private async _readData() {
    const observable = this.getMyData();

    this.userData = observable;
  }
}
