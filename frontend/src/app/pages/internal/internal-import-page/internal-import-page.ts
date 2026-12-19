import { Component, inject, signal } from '@angular/core';
import { form, FormRoot, required, submit } from '@angular/forms/signals';
import { ArticleCard } from '../../../components/article-card/article-card';
import { ErrorList } from '../../../components/error-list/error-list';
import { BarcodeInput } from '../../../components/form/barcode-input/barcode-input';
import { Button } from '../../../components/form/button/button';
import { LoadingSpinner } from '../../../components/loading-spinner/loading-spinner';
import { InternalItemWithListModel } from '../../../models';
import { getError, Resource } from '../../../services/api-service';
import { InternalService } from '../../../services/internal-service';
import { SoundService } from '../../../services/sound-service';

@Component({
  selector: 'internal-import-page',
  imports: [FormRoot, Button, ErrorList, LoadingSpinner, ArticleCard, BarcodeInput],
  templateUrl: './internal-import-page.html',
  styleUrl: './internal-import-page.css',
})
export class InternalImportPage {
  private internalService = inject(InternalService);
  private soundService = inject(SoundService);

  public resource = signal<Resource<InternalItemWithListModel, null> | null>(null)
  public lastArticle = signal<InternalItemWithListModel | null>(null);

  private model = signal<{ barcode: number }>({ barcode: NaN })
  public form = form(this.model, (schemaPath) => {
    required(schemaPath.barcode, { message: "Barcode muss eingegeben werden" })
  }, {
    submission: {
      action: async (fieldTree) => {
        const resource = this.internalService.importItem(fieldTree().value());
        resource.subscribe(res => {
          this.resource.set(res);

          if (res.state == "done") {
            this.lastArticle.set(res.value);
          }
        })

        const error = await getError(resource);
        if (error) {
          if (error.raw.statusCode == 306) {// already imported
            this.soundService.playPop()
            this.lastArticle.set(error.raw.rawResponse.error)
            fieldTree().reset({ barcode: NaN })
          } else {
            this.soundService.playErr()
          }

          return error
        };

        this.soundService.playOk()
        fieldTree().reset({ barcode: NaN })

        return null;
      }
    }
  })

  submit() {
    submit(this.form);
    //this.form().reset({ barcode: NaN })
  }

}
