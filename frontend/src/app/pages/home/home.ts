import { Component, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { Router } from '@angular/router';

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './home.html',
  styleUrl: './home.css',
})
export class Home {
  private readonly formBuilder = inject(FormBuilder);
  private readonly router = inject(Router);

  readonly searchForm = this.formBuilder.nonNullable.group({
    location: '',
    check_in: '',
    check_out: '',
  });

  search(): void {
    const values = this.searchForm.getRawValue();
    const location = values.location.trim();
    void this.router.navigate(['/hotels'], {
      queryParams: {
        ...(location ? { location } : {}),
        ...(values.check_in ? { check_in: values.check_in } : {}),
        ...(values.check_out ? { check_out: values.check_out } : {}),
      },
    });
  }

  readonly today = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}
