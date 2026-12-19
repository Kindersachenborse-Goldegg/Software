import { Component, input } from '@angular/core';
import { InternalListModel, InternalUserWithListModel } from '../../models';
import { BeanConfig } from '../article-list/article-list';
import { UserCard } from '../user-card/user-card';

@Component({
  selector: 'user-list',
  imports: [UserCard],
  templateUrl: './user-list.html',
  styleUrl: './user-list.css',
})
export class UserList {
  public userBean = input.required<BeanConfig<InternalUserWithListModel>>()
  public listBean = input.required<BeanConfig<InternalListModel>>()
  public users = input.required<InternalUserWithListModel[]>();
}
