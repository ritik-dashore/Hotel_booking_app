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
  });

  search(): void {
    const location = this.searchForm.controls.location.value.trim();
    void this.router.navigate(['/hotels'], {
      queryParams: location ? { location } : {},
    });
  }
}
