import { Router } from '@angular/router';
import { TestBed } from '@angular/core/testing';
import { vi } from 'vitest';

import { Home } from './home';

describe('Home', () => {
  it('passes the selected dates when searching for hotels', async () => {
    const navigate = vi.fn().mockResolvedValue(true);
    await TestBed.configureTestingModule({
      imports: [Home],
      providers: [{ provide: Router, useValue: { navigate } }],
    }).compileComponents();

    const fixture = TestBed.createComponent(Home);
    fixture.detectChanges();
    fixture.componentInstance.searchForm.setValue({
      location: 'Goa',
      check_in: '2027-01-10',
      check_out: '2027-01-14',
    });

    fixture.nativeElement.querySelector('form').dispatchEvent(
      new Event('submit', { bubbles: true, cancelable: true }),
    );

    expect(navigate).toHaveBeenCalledWith(['/hotels'], {
      queryParams: {
        location: 'Goa',
        check_in: '2027-01-10',
        check_out: '2027-01-14',
      },
    });
  });
});
