package org.example.store.model.dto;

import jakarta.validation.constraints.FutureOrPresent;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import lombok.*;

import java.io.Serial;
import java.io.Serializable;
import java.time.LocalDate;
import java.time.LocalTime;

@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder(toBuilder = true)
@ToString
public class BookingCreateRequest implements Serializable {
    @Serial
    private static final long serialVersionUID = 1L;

    @NotNull(message = "Court ID is required.")
    @Positive(message = "Court ID must be a positive number.")
    private Long courtId;

    @NotNull(message = "Customer ID is required.")
    @Positive(message = "Customer ID must be a positive number.")
    private Long customerId;

    @NotNull(message = "Booking date is required.")
    @FutureOrPresent(message = "Booking date must be today or in the future.")
    private LocalDate bookingDate;

    @NotNull(message = "Start time is required.")
    private LocalTime startTime;

    @NotNull(message = "End time is required.")
    private LocalTime endTime;
}
