import { CurrencyPipe } from '@angular/common';
import { Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import { InternalItemWithListModel } from '../../models';
import { Bean } from '../bean/bean';

@Component({
  selector: 'article-card',
  imports: [CurrencyPipe, Bean, RouterLink],
  templateUrl: './article-card.html',
  styleUrl: './article-card.css',
})
export class ArticleCard {
  public item = input.required<InternalItemWithListModel>();
}
