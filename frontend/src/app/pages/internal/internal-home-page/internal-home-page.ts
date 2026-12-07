import { Component, inject, signal } from '@angular/core';
import { form, FormRoot, required, submit } from '@angular/forms/signals';
import { Router } from '@angular/router';
import { ErrorList } from '../../../components/error-list/error-list';
import { BarcodeStringInput } from '../../../components/form/barcode-input/barcode-input';
import { Button } from '../../../components/form/button/button';
import { LoadingSpinner } from '../../../components/loading-spinner/loading-spinner';
import { Resource } from '../../../services/api-service';

@Component({
  selector: 'internal-home-page',
  imports: [Button, BarcodeStringInput, ErrorList, LoadingSpinner, FormRoot],
  templateUrl: './internal-home-page.html',
  styleUrl: './internal-home-page.css',
})
export class InternalHomePage {
  private router = inject(Router);

  async navigate(...parts: string[]) {
    await this.router.navigate(["internal"].concat(parts))
  }

  public isBarcodeOpen = signal<boolean>(false);
  public resource = signal<Resource<unknown, null> | null>(null)
  private model = signal<{ barcode: string }>({ barcode: "" })
  public form = form(this.model, (schemaPath) => {
    required(schemaPath.barcode, { message: "Barcode muss eingegeben werden" })
  }, {
    submission: {
      action: async (fieldTree) => {
        this.isBarcodeOpen.set(false);
        await this.router.navigate(["internal", "search"], { queryParams: { query: fieldTree().value().barcode } })
        return null;
      }
    }
  })

  submit() {
    submit(this.form);
    //this.form().reset({ barcode: NaN })
  }
}
