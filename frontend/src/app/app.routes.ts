import { Routes } from '@angular/router';
import { InternalHomePage } from './pages/internal/internal-home-page/internal-home-page';
import { InternalImportPage } from './pages/internal/internal-import-page/internal-import-page';
import { InternalSearchPage } from './pages/internal/internal-search-page/internal-search-page';
import { InternalSellPage } from './pages/internal/internal-sell-page/internal-sell-page';
import { LoginPage } from './pages/login-page/login-page';
import { PublicBase } from './pages/public/public-base/public-base';
import { PublicHomePage } from './pages/public/public-home-page/public-home-page';
import { PublicListPage } from './pages/public/public-list-page/public-list-page';
import { RegisterPage } from './pages/public/register-page/register-page';
import { ResetPasswordPage } from './pages/public/reset-password-page/reset-password-page';
import { SetPasswordPage } from './pages/public/set-password-page/set-password-page';
import { VerifyEmailPage } from './pages/public/verify-email-page/verify-email-page';

export const routes: Routes = [
    {
        path: "login",
        component: LoginPage
    },
    {
        path: "public",
        component: PublicBase,
        children: [
            {
                path: "register",
                component: RegisterPage
            },
            {
                path: "reset-password",
                component: ResetPasswordPage
            },
            {
                path: "set-password",
                component: SetPasswordPage
            },
            {
                path: "verify-email",
                component: VerifyEmailPage
            },
            {
                path: "list/:id",
                component: PublicListPage
            },
            {
                path: "",
                pathMatch: "full",
                component: PublicHomePage
            }
        ]
    },

    {
        path: "internal",
        component: PublicBase, //TODO change
        children: [
            {
                path: "import",
                component: InternalImportPage
            },
            {
                path: "search",
                component: InternalSearchPage
            },
            {
                path: "sell",
                component: InternalSellPage
            },
            {
                path: "sell/:id",
                component: InternalSellPage
            },
            {
                path: "",
                component: InternalHomePage
            }
        ]
    },

    {
        path: "",
        pathMatch: "full",
        redirectTo: "login"
    }
];
