import { Component, computed, inject, signal } from '@angular/core';
import { BeanConfig } from '../../../components/article-list/article-list';
import { FullscreenSpinner } from '../../../components/fullscreen-spinner/fullscreen-spinner';
import { UserList } from '../../../components/user-list/user-list';
import { InternalListModel, InternalUserWithListModel } from '../../../models';
import { Resource } from '../../../services/api-service';
import { InternalService } from '../../../services/internal-service';

@Component({
  selector: 'internal-user-page',
  imports: [UserList, FullscreenSpinner],
  templateUrl: './internal-user-page.html',
  styleUrl: './internal-user-page.css',
})
export class InternalUserPage {
  public beanValue: BeanConfig<InternalUserWithListModel> = {
    type: "bean",
    name: "",
    getter: (user) => {
      const allImported = user.lists.every(l => l.importedCount == l.itemCount);
      const anyImported = user.lists.filter(l => l.importedCount > 0).length != 0;
      let className = "red";

      if (anyImported) {
        className = "yellow";
      }
      if (allImported) {
        className = "green";
      }
      return {
        value: `${user.lists.length} Liste${user.lists.length == 1 ? '' : 'n'}`,
        class: className
      }
    }
  }

  public listBean: BeanConfig<InternalListModel> = {
    type: "bean",
    name: "",
    getter: (list) => {
      const allImported = list.importedCount == list.itemCount;
      const anyImported = list.importedCount > 0;
      let className = "red";

      if (anyImported) {
        className = "yellow";
      }
      if (allImported) {
        className = "green";
      }
      return {
        value: `${list.importedCount}/${list.itemCount} Artikel`,
        class: className
      }
    }
  }

  public users = computed(() => this.resource() == null ? [] : this.resource()!.value);
  public resource = signal<Resource<InternalUserWithListModel[]> | null>(null);
  public internalService = inject(InternalService);

  constructor() {
    const obs = this.internalService.getSellers();

    obs.subscribe(o => {
      this.resource.set(o);
    })
  }
}
