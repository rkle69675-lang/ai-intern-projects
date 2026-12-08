package org.example.store.service;

import org.example.store.exception.DuplicateResourceException;
import org.example.store.mapper.BookingMapper;
import org.example.store.model.dto.BookingCreateRequest;
import org.example.store.model.dto.BookingDTO;
import org.example.store.model.dto.CourtAvailabilityDTO;
import org.example.store.model.entity.Booking;
import org.example.store.model.entity.BookingStatus;
import org.example.store.model.entity.Court;
import org.example.store.model.entity.Customer;
import org.example.store.repository.BookingRepo;
import org.example.store.repository.CourtRepo;
import org.example.store.repository.CustomerRepo;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class BookingServiceTest {
    private static final LocalDate DATE = LocalDate.of(2026, 12, 10);

    @Mock
    private BookingRepo bookingRepo;

    @Mock
    private CourtRepo courtRepo;

    @Mock
    private CustomerRepo customerRepo;

    @Mock
    private BookingMapper bookingMapper;

    @Mock
    private BookingLockService bookingLockService;

    @InjectMocks
    private BookingService bookingService;

    private BookingCreateRequest request() {
        return BookingCreateRequest.builder().courtId(1L).customerId(1L).bookingDate(DATE).startTime(LocalTime.of(9, 0))
                .endTime(LocalTime.of(10, 0)).build();
    }

    private Court court(int capacity) {
        Court court = new Court();
        court.setId(1L);
        court.setName("羽毛球馆 1 号场");
        court.setCapacity(capacity);
        return court;
    }

    private Booking booking(BookingStatus status) {
        Booking booking = new Booking();
        booking.setId(7L);
        booking.setCourt(court(1));
        Customer customer = new Customer();
        customer.setId(1L);
        booking.setCustomer(customer);
        booking.setBookingDate(DATE);
        booking.setStartTime(LocalTime.of(9, 0));
        booking.setEndTime(LocalTime.of(10, 0));
        booking.setStatus(status);
        return booking;
    }

    private void stubHappyPath() {
        when(courtRepo.findById(1L)).thenReturn(Optional.of(court(1)));
        when(customerRepo.existsById(1L)).thenReturn(true);
        when(bookingLockService.tryLock(anyString(), any())).thenReturn(Optional.of("token-1"));
    }

    @Test
    void create_success_savesBookedBooking() {
        stubHappyPath();
        when(bookingRepo.findByCourtIdAndBookingDateAndStartTime(1L, DATE, LocalTime.of(9, 0))).thenReturn(List.of());
        Booking toSave = booking(BookingStatus.BOOKED);
        when(bookingMapper.toEntity(any(BookingCreateRequest.class))).thenReturn(toSave);
        when(bookingRepo.save(toSave)).thenReturn(toSave);
        BookingDTO expected = BookingDTO.builder().id(7L).status(BookingStatus.BOOKED).build();
        when(bookingMapper.toDTO(toSave)).thenReturn(expected);

        BookingDTO result = bookingService.create(request());

        assertEquals(BookingStatus.BOOKED, result.getStatus());
        verify(bookingRepo).save(toSave);
        verify(bookingLockService).unlock(anyString(), eq("token-1"));
    }

    @Test
    void create_duplicateBookedSlot_throwsDuplicateAndNeverSaves() {
        stubHappyPath();
        when(bookingRepo.findByCourtIdAndBookingDateAndStartTime(1L, DATE, LocalTime.of(9, 0)))
                .thenReturn(List.of(booking(BookingStatus.BOOKED)));

        DuplicateResourceException ex = assertThrows(DuplicateResourceException.class,
                () -> bookingService.create(request()));

        assertTrue(ex.getMessage().contains("已被预约"));
        verify(bookingRepo, never()).save(any());
        verify(bookingLockService).unlock(anyString(), eq("token-1"));
    }

    @Test
    void create_lockHeldByAnotherRequest_throwsDuplicateAndNeverSaves() {
        when(courtRepo.findById(1L)).thenReturn(Optional.of(court(1)));
        when(customerRepo.existsById(1L)).thenReturn(true);
        when(bookingLockService.tryLock(anyString(), any())).thenReturn(Optional.empty());

        assertThrows(DuplicateResourceException.class, () -> bookingService.create(request()));

        verify(bookingRepo, never()).findByCourtIdAndBookingDateAndStartTime(any(), any(), any());
        verify(bookingRepo, never()).save(any());
    }

    @Test
    void create_afterCancel_reactivatesCancelledBookingInsteadOfInserting() {
        stubHappyPath();
        Booking cancelled = booking(BookingStatus.CANCELLED);
        when(bookingRepo.findByCourtIdAndBookingDateAndStartTime(1L, DATE, LocalTime.of(9, 0)))
                .thenReturn(List.of(cancelled));
        when(bookingRepo.save(cancelled)).thenReturn(cancelled);
        when(bookingMapper.toDTO(cancelled))
                .thenReturn(BookingDTO.builder().id(7L).status(BookingStatus.BOOKED).build());

        BookingDTO result = bookingService.create(request());

        assertEquals(BookingStatus.BOOKED, result.getStatus());
        assertEquals(BookingStatus.BOOKED, cancelled.getStatus());
        verify(bookingMapper, never()).toEntity(any(BookingCreateRequest.class));
        verify(bookingRepo).save(cancelled);
    }

    @Test
    void create_endTimeNotAfterStartTime_throwsIllegalArgument() {
        BookingCreateRequest bad = request();
        bad.setEndTime(LocalTime.of(9, 0));

        assertThrows(IllegalArgumentException.class, () -> bookingService.create(bad));

        verify(bookingLockService, never()).tryLock(anyString(), any());
    }

    @Test
    void cancel_success_setsStatusCancelled() {
        Booking booked = booking(BookingStatus.BOOKED);
        when(bookingRepo.findById(7L)).thenReturn(Optional.of(booked));
        when(bookingRepo.save(booked)).thenReturn(booked);
        when(bookingMapper.toDTO(booked))
                .thenReturn(BookingDTO.builder().id(7L).status(BookingStatus.CANCELLED).build());

        Optional<BookingDTO> result = bookingService.cancel(7L);

        assertTrue(result.isPresent());
        assertEquals(BookingStatus.CANCELLED, result.get().getStatus());
        assertEquals(BookingStatus.CANCELLED, booked.getStatus());
    }

    @Test
    void cancel_alreadyCancelled_throwsIllegalArgument() {
        when(bookingRepo.findById(7L)).thenReturn(Optional.of(booking(BookingStatus.CANCELLED)));

        assertThrows(IllegalArgumentException.class, () -> bookingService.cancel(7L));

        verify(bookingRepo, never()).save(any());
    }

    @Test
    void cancel_notFound_returnsEmpty() {
        when(bookingRepo.findById(99L)).thenReturn(Optional.empty());

        assertTrue(bookingService.cancel(99L).isEmpty());
    }

    @Test
    void getAvailability_marksBookedSlotUnavailableAndOthersAvailable() {
        when(courtRepo.findById(1L)).thenReturn(Optional.of(court(1)));
        when(bookingRepo.findByCourtIdAndBookingDateAndStatus(1L, DATE, BookingStatus.BOOKED))
                .thenReturn(List.of(booking(BookingStatus.BOOKED)));

        CourtAvailabilityDTO result = bookingService.getAvailability(1L, DATE);

        assertEquals(1L, result.getCourtId());
        assertEquals(DATE, result.getDate());
        assertEquals(BookingService.CLOSE_HOUR - BookingService.OPEN_HOUR, result.getSlots().size());
        result.getSlots().forEach(slot -> {
            if (slot.getStartTime().equals(LocalTime.of(9, 0))) {
                assertEquals(1, slot.getBookedCount());
                assertFalse(slot.isAvailable());
            } else {
                assertEquals(0, slot.getBookedCount());
                assertTrue(slot.isAvailable());
            }
            assertEquals(1, slot.getCapacity());
        });
    }

    @Test
    void getAvailability_capacityTwo_allowsOneMoreBookingInSameSlot() {
        when(courtRepo.findById(1L)).thenReturn(Optional.of(court(2)));
        when(bookingRepo.findByCourtIdAndBookingDateAndStatus(1L, DATE, BookingStatus.BOOKED))
                .thenReturn(List.of(booking(BookingStatus.BOOKED)));

        CourtAvailabilityDTO result = bookingService.getAvailability(1L, DATE);

        assertTrue(result.getSlots().stream().filter(slot -> slot.getStartTime().equals(LocalTime.of(9, 0))).findFirst()
                .orElseThrow().isAvailable());
    }
}
