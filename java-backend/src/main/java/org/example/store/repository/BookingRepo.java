package org.example.store.repository;

import org.example.store.model.entity.Booking;
import org.example.store.model.entity.BookingStatus;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;

@Repository
public interface BookingRepo extends JpaRepository<Booking, Long> {
    List<Booking> findByCourtIdAndBookingDateAndStartTime(Long courtId, LocalDate bookingDate, LocalTime startTime);

    List<Booking> findByCourtIdAndBookingDateAndStatus(Long courtId, LocalDate bookingDate, BookingStatus status);

    long countByCourtIdAndBookingDateAndStartTimeAndStatus(Long courtId, LocalDate bookingDate, LocalTime startTime,
            BookingStatus status);
}
