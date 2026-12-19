import { Routes } from '@angular/router';

export const authRoutes: Routes = [
  {
    path: 'login',
    redirectTo: '/home',
    pathMatch: 'full'
  },
  {
    path: 'register',
    redirectTo: '/home',
    pathMatch: 'full'
  },
  {
    path: '',
    redirectTo: '/home',
    pathMatch: 'full'
  }
];
