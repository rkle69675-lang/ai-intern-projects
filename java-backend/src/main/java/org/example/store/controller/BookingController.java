package org.example.store.controller;

import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Positive;
import lombok.RequiredArgsConstructor;
import org.example.store.model.dto.BookingCreateRequest;
import org.example.store.model.dto.BookingDTO;
import org.example.store.model.dto.CourtAvailabilityDTO;
import org.example.store.service.BookingService;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;

@RestController
@RequestMapping("api/v1/bookings")
@Tag(name = "Bookings", description = "Operations About Court Bookings")
@RequiredArgsConstructor
@Validated
public class BookingController {
    private final BookingService bookingService;

    @GetMapping("/{id}")
    public ResponseEntity<BookingDTO> findById(
            @Positive(message = "Booking ID must be a positive number.") @PathVariable Long id) {
        return bookingService.findById(id).map(ResponseEntity::ok).orElse(ResponseEntity.notFound().build());
    }

    @GetMapping("/availability")
    public ResponseEntity<CourtAvailabilityDTO> getAvailability(
            @Positive(message = "Court ID must be a positive number.") @RequestParam Long courtId,
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date) {
        return ResponseEntity.ok(bookingService.getAvailability(courtId, date));
    }

    @PostMapping
    public ResponseEntity<BookingDTO> create(@Valid @RequestBody BookingCreateRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(bookingService.create(request));
    }

    @PostMapping("/{id}/cancel")
    public ResponseEntity<BookingDTO> cancel(
            @Positive(message = "Booking ID must be a positive number.") @PathVariable Long id) {
        return bookingService.cancel(id).map(ResponseEntity::ok).orElse(ResponseEntity.notFound().build());
    }
}
