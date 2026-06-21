import { Injectable } from '@angular/core';

@Injectable({
  providedIn: 'root'
})
export class ImageService {
  constructor() { }

  // Image URLs for pregnancy and diabetes detection
  getImages() {
    return {
      hero: 'https://images.unsplash.com/photo-1576091160550-2173dba999ef?w=800&h=600&fit=crop',
      medical: 'https://images.unsplash.com/photo-1579684385127-1c9f3325d5d8?w=400&h=300&fit=crop',
      dashboard: 'https://images.unsplash.com/photo-1559757148-5c350d0d3c56?w=600&h=400&fit=crop',
      pregnancy: 'https://images.unsplash.com/photo-1571019613454-1cb2f99b2d8b?w=400&h=300&fit=crop',
      diabetes: 'https://images.unsplash.com/photo-1559757148-5c350d0d3c56?w=400&h=300&fit=crop',
      health: 'https://images.unsplash.com/photo-1576091160550-2173dba999ef?w=400&h=300&fit=crop',
      motherBaby: 'https://images.unsplash.com/photo-1571019613454-1cb2f99b2d8b?w=600&h=400&fit=crop',
      medicalTest: 'https://images.unsplash.com/photo-1559757148-5c350d0d3c56?w=600&h=400&fit=crop',
      doctor: 'https://images.unsplash.com/photo-1559757148-5c350d0d3c56?w=400&h=400&fit=crop',
      ultrasound: 'https://images.unsplash.com/photo-1571019613454-1cb2f99b2d8b?w=500&h=350&fit=crop'
    };
  }

  getHeroImage(): string {
    return this.getImages().hero;
  }

  getMedicalImage(): string {
    return this.getImages().medical;
  }

  getDashboardImage(): string {
    return this.getImages().dashboard;
  }

  getPregnancyImage(): string {
    return this.getImages().pregnancy;
  }

  getDiabetesImage(): string {
    return this.getImages().diabetes;
  }
}
