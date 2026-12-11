import { Component, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Button } from '../../../components/form/button/button';
import { LoadingSpinner } from '../../../components/loading-spinner/loading-spinner';
import { getError, Resource } from '../../../services/api-service';
import { UserService } from '../../../services/user-service';

@Component({
  selector: 'verify-email-page',
  imports: [Button, LoadingSpinner, RouterLink],
  templateUrl: './verify-email-page.html',
  styleUrl: './verify-email-page.css',
})
export class VerifyEmailPage implements OnInit {
  private userService = inject(UserService);
  private router = inject(Router);
  private activatedRoute = inject(ActivatedRoute);

  public resource = signal<Resource<string> | null>(null);
  public failed = signal<boolean>(false);

  ngOnInit(): void {
    const secret = this.activatedRoute.snapshot.queryParamMap.get('sec');
    if (!secret) {
      this.router.navigate(['/login']);
      return;
    }

    const resource = this.userService.verifyEmail(secret);
    resource.subscribe((res) => {
      this.resource.set(res);
    });

    void getError(resource).then((error) => {
      if (error) {
        this.failed.set(true);
      }
    });
  }
}
