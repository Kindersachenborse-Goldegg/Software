import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import { InternalListModel, InternalUserWithListModel } from '../../models';
import { BeanConfig } from '../article-list/article-list';
import { Bean } from '../bean/bean';

@Component({
  selector: 'user-card',
  imports: [Bean, RouterLink],
  templateUrl: './user-card.html',
  styleUrl: './user-card.css',
})
export class UserCard {
  public user = input.required<InternalUserWithListModel>()
  public userBean = input.required<BeanConfig<InternalUserWithListModel>>();
  public listBean = input.required<BeanConfig<InternalListModel>>();
}
